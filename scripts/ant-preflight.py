#!/usr/bin/env python3
"""Compare stock WL1271 firmware streams with KGW42N's recovery BTS, offline."""

import argparse
from collections import Counter
import struct

from bootimg import ramdisk_entries, read_image
from ext4 import Ext4, S_IFMT, S_IFREG


BTS_PATH = "firmware/image/TIInit_7.6.15.bts"


def stock_streams(image):
    fs = Ext4(image)
    try:
        return [stock_firmware(fs, name) for name in ("wl1271.bin", "wl1271_ANT.bin")]
    finally:
        fs.m.close()
        fs.f.close()


def stock_firmware(fs, name):
    path = "/etc/firmware/" + name
    inode = fs.lookup(path)
    if inode is None or inode["mode"] & S_IFMT != S_IFREG:
        raise ValueError(f"{path} is missing from the stock system image")
    return fs.read(inode)


def hci_packets(data, label):
    if not data:
        raise ValueError(f"{label} has no HCI commands")
    offset = 0
    while offset < len(data):
        end = offset + 4
        if end > len(data) or data[offset] != 1:
            raise ValueError(f"{label}: invalid H4 command header at offset {offset}")
        opcode, size = struct.unpack_from("<HB", data, offset + 1)
        if end + size > len(data):
            raise ValueError(f"{label}: truncated HCI command at offset {offset}")
        yield opcode, data[end:end + size]
        offset = end + size


def write_addresses(packets, label):
    addresses = set()
    for opcode, payload in packets:
        if opcode != 0xFF05:
            continue
        if len(payload) < 5 or payload[4] != len(payload) - 5:
            raise ValueError(f"{label}: invalid 0xff05 write-memory command")
        start, size = struct.unpack_from("<IB", payload)
        addresses.update(range(start, start + size))
    return addresses


def bts_action(data, offset, expected):
    if offset + 4 > len(data):
        raise ValueError(f"truncated BTS action header at offset {offset}")
    kind, size = struct.unpack_from("<HH", data, offset)
    end = offset + 4 + size
    if kind != expected or end > len(data):
        raise ValueError(f"expected complete BTS action type {expected} at offset {offset}")
    return data[offset + 4:end], end


def bts_commands(data):
    """Read the send/wait pairs emitted by scripts/hci2bts.py."""
    if len(data) < 32 or data[:8] != b"BTSB\x01\x00\x00\x00":
        raise ValueError("expected a version 1 BTS header")
    offset = 32
    commands = bytearray()
    while offset < len(data):
        packet, offset = bts_action(data, offset, 1)
        frames = list(hci_packets(packet, "BTS send action"))
        if len(frames) != 1:
            raise ValueError("BTS send action must contain one HCI command")
        opcode, _ = frames[0]
        wait, offset = bts_action(data, offset, 2)
        event = struct.pack("<4BHB", 4, 0x0E, 4, 1, opcode, 0)
        if wait[4:] != struct.pack("<I", len(event)) + event:
            raise ValueError(f"BTS wait action does not match opcode 0x{opcode:04x}")
        commands.extend(packet)
    return bytes(commands)


def recovery_commands(image):
    matches = [entry for entry in ramdisk_entries(read_image(image))
               if entry["name"] == BTS_PATH]
    if len(matches) != 1 or matches[0]["mode"] & S_IFMT != S_IFREG:
        raise ValueError(f"expected one {BTS_PATH} file in the recovery ramdisk")
    return bts_commands(matches[0]["data"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_system", help="read-only ext filesystem image of stock /system")
    parser.add_argument("recovery", help="KGW42N Android recovery image")
    args = parser.parse_args()
    try:
        bluetooth, ant = stock_streams(args.stock_system)
        loaded = recovery_commands(args.recovery)
        bluetooth_packets = list(hci_packets(bluetooth, "stock Bluetooth"))
        ant_packets = list(hci_packets(ant, "stock ANT"))
        loaded_packets = list(hci_packets(loaded, "recovery BTS"))
        bluetooth_writes = write_addresses(bluetooth_packets, "stock Bluetooth")
        ant_writes = write_addresses(ant_packets, "stock ANT")
    except (OSError, ValueError, struct.error) as exc:
        parser.exit(1, f"ANT+ preflight: {exc}\n")

    print(f"Stock Bluetooth: {len(bluetooth_packets)} HCI commands")
    print(f"Stock ANT: {len(ant_packets)} HCI commands")
    opcodes = Counter(opcode for opcode, _ in ant_packets)
    print("Stock ANT opcodes:", ", ".join(f"0x{opcode:04x} x{count}"
                                        for opcode, count in sorted(opcodes.items())))
    print(f"0xff05 address overlap: {len(bluetooth_writes & ant_writes)} bytes")
    print(f"Recovery BTS: {len(loaded_packets)} HCI send actions")
    if loaded == bluetooth:
        print("Recovery BTS command bytes match stock Bluetooth firmware only.")
    elif loaded == bluetooth + ant:
        print("Recovery BTS command bytes match stock Bluetooth followed by stock ANT.")
    else:
        print("Recovery BTS has a different command sequence from either stock composition.")
    print("Controller activation and Wear coexistence require hardware verification.")


if __name__ == "__main__":
    main()
