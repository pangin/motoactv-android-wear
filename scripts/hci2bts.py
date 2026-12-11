#!/usr/bin/env python3
"""hci2bts.py - turn a plain stream of HCI commands into a TI init script (.bts).

  hci2bts.py <commands> <output .bts>     convert, and list what the stream holds
  hci2bts.py <commands>                   only list

Motorola's firmware for the MOTOACTV's WL1271 (/system/etc/firmware/wl1271.bin on the stock
firmware) is a plain sequence of HCI command packets: what the stock hciattach sends to the chip
one by one, each answered by a Command Complete event. TI's shared transport driver (kernel
patch 0005) runs an init script in TI's .bts format instead: a 32-byte header (magic "BTSB",
version 1), then actions of the form type (u16), size (u16), data. Every command becomes a
"send" action (type 1, the packet as it is) followed by a "wait for event" action (type 2:
timeout in ms, size and bytes of the expected Command Complete), which is how TI's own scripts
pace a chip. The driver itself leaves out a command that changes the chip's UART speed (0xFF36):
the speed is set through uim-sysfs.

The output contains the firmware it was made from and belongs to whoever owns that: keep it out
of the repository. Standard library only.
"""

import struct
import sys

BTS_MAGIC = 0x42535442          # "BTSB" as the bytes lie in the file
ACTION_SEND_COMMAND = 1
ACTION_WAIT_EVENT = 2
WAIT_MS = 1000                  # the driver's own CMD_RESP_TIME


def commands(data):
    """Yield (offset, opcode, packet) for every HCI command packet; fail on anything else."""
    off = 0
    while off < len(data):
        if data[off] != 0x01 or off + 4 > len(data):
            raise SystemExit("offset %d: not an HCI command packet (type 0x%02x)" % (off, data[off]))
        opcode, plen = struct.unpack_from("<HB", data, off + 1)
        end = off + 4 + plen
        if end > len(data):
            raise SystemExit("offset %d: command 0x%04x runs past the end of the file" % (off, opcode))
        yield off, opcode, data[off:end]
        off = end


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__.split("\n\n")[0])
    data = open(sys.argv[1], "rb").read()
    cmds = list(commands(data))
    count = {}
    for _off, opcode, _pkt in cmds:
        count[opcode] = count.get(opcode, 0) + 1
    print("%s: %d bytes, %d HCI commands" % (sys.argv[1], len(data), len(cmds)))
    for opcode in sorted(count):
        note = "  (UART speed: left to uim-sysfs by the driver)" if opcode == 0xFF36 else ""
        print("  0x%04x x%d%s" % (opcode, count[opcode], note))
    if len(sys.argv) == 2:
        return
    out = bytearray(struct.pack("<II", BTS_MAGIC, 1) + bytes(24))
    for _off, opcode, pkt in cmds:
        out += struct.pack("<HH", ACTION_SEND_COMMAND, len(pkt)) + pkt
        event = bytes([0x04, 0x0E, 0x04, 0x01]) + struct.pack("<H", opcode) + b"\x00"
        out += struct.pack("<HHII", ACTION_WAIT_EVENT, 8 + len(event), WAIT_MS, len(event)) + event
    with open(sys.argv[2], "wb") as f:
        f.write(out)
    print("%s: %d bytes" % (sys.argv[2], len(out)))


main()
