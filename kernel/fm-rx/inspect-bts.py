#!/usr/bin/env python3
"""Summarize FD35 common/RX scripts without emitting or transmitting payloads."""
import argparse
import hashlib
import struct
from pathlib import Path


def inspect(path):
    data = path.read_bytes()
    if len(data) < 32 or data[:4] != b"BTSB":
        raise ValueError("invalid BTS header")
    offset = 32
    writes = 0
    first_bulk = None
    delays = []
    waiting = False
    while offset < len(data):
        if offset + 4 > len(data):
            raise ValueError("truncated action header")
        kind, size = struct.unpack_from("<HH", data, offset)
        offset += 4
        action = data[offset:offset + size]
        if len(action) != size:
            raise ValueError("truncated action")
        offset += size
        if kind == 1:
            if (waiting or size < 7 or action[:3] != b"\x01\x35\xfd"
                    or action[3] != size - 4 or action[5] != size - 7 or action[6]):
                raise ValueError("unexpected FD35 write")
            writes += 1
            waiting = True
            if first_bulk is None and action[4] == 101 and action[5] > 4:
                first_bulk = (writes, action[5])
        elif kind == 2:
            if (not waiting or size != 15 or struct.unpack_from("<I", action, 4)[0] != 7
                    or action[8:] != bytes.fromhex("04 0e 04 00 35 fd 00")):
                raise ValueError("unexpected FD35 completion")
            waiting = False
        elif kind == 4 and size == 4:
            delays.append(struct.unpack("<I", action)[0])
        elif kind != 6:
            raise ValueError(f"unexpected action {kind}")
    if waiting or not writes:
        raise ValueError("incomplete command sequence")
    print(f"{path.name}: sha256={hashlib.sha256(data).hexdigest()} writes={writes} "
          f"delays_ms={delays}")
    if first_bulk:
        ordinal, width = first_bulk
        print(f"  first bulk CODE_DOWNLOAD: write={ordinal} payload={width} "
              f"experimental_ch8_length_field={width + 3} total_bytes={width + 5}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    for file in parser.parse_args().files:
        try:
            inspect(file)
        except (OSError, ValueError) as error:
            parser.exit(1, f"{file}: {error}\n")
