#!/usr/bin/env python3
"""logger-v1.py - print a raw dump of an Android log buffer in the old (v1) kernel format.

  logger-v1.py <dump> [--events]

Android 4.4's logcat cannot read the 2.6.32 kernel's log buffers ("read: unexpected length"):
it expects the v2 entry header, which this kernel's logger driver does not provide. The buffers
can still be dumped raw on the watch, one entry per read(), for example
    dd if=/dev/log/main of=/data/local/tmp/main.bin bs=8192 &   (then kill it after a second)
and read here. Output is close to `logcat -v threadtime`.

v1 entry: u16 payload length, u16 padding, s32 pid, s32 tid, s32 sec, s32 nsec, payload.
Text buffers carry: priority byte, tag, NUL, message, NUL. The events buffer carries a binary
tag number and value; with --events those are printed as a tag number and a hex dump.
"""

import struct
import sys
import time

PRIORITY = "??VDIWEFS"


def entries(data):
    off = 0
    while off + 20 <= len(data):
        length, _pad, pid, tid, sec, nsec = struct.unpack_from("<HHiiii", data, off)
        payload = data[off + 20:off + 20 + length]
        if len(payload) < length:
            break
        yield pid, tid, sec, nsec, payload
        off += 20 + length


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        data = f.read()
    events = "--events" in sys.argv
    out = sys.stdout
    if hasattr(out, "reconfigure"):
        out.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    for pid, tid, sec, nsec, payload in entries(data):
        stamp = time.strftime("%m-%d %H:%M:%S", time.gmtime(sec)) + ".%03d" % (nsec // 1000000)
        if events:
            tag = struct.unpack_from("<I", payload, 0)[0] if len(payload) >= 4 else -1
            print("%s %5d %5d E %d: %s" % (stamp, pid, tid, tag, payload[4:].hex()))
            continue
        prio = PRIORITY[payload[0]] if payload and payload[0] < len(PRIORITY) else "?"
        rest = payload[1:]
        tag, _, msg = rest.partition(b"\0")
        msg = msg.rstrip(b"\0").decode("utf-8", "replace")
        tag = tag.decode("utf-8", "replace")
        for line in msg.split("\n") or [""]:
            print("%s %5d %5d %s %s: %s" % (stamp, pid, tid, prio, tag, line))


if __name__ == "__main__":
    main()
