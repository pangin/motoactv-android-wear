#!/usr/bin/env python3
"""logger-v1.py - print raw dumps of an Android log buffer in the old (v1) kernel format.

  logger-v1.py [--events [--tags <event-log-tags>]] <dump> [<dump> ...]

Android 4.4's logcat cannot read the 2.6.32 kernel's log buffers ("read: unexpected length"):
it expects the v2 entry header, which this kernel's logger driver does not provide. The buffers
can still be dumped raw on the watch, one entry per read(), for example
    dd if=/dev/log/main of=/tmp/main.bin bs=8192 &   (then kill it after a second)
and read here. Output is close to `logcat -v threadtime`.

A dump holds what the ring buffer held at that moment. Several dumps of the same buffer, taken
one after another (scripts/slot-test.sh does that while it watches an image), are merged: every
entry is printed once, in time order, so the output reaches back further than any one dump.

v1 entry: u16 payload length, u16 padding, s32 pid, s32 tid, s32 sec, s32 nsec, payload.
Text buffers carry: priority byte, tag, NUL, message, NUL. The events buffer carries a binary
tag number and a typed value. With --events alone they are printed as the tag number and a hex
dump of the value. --tags names the system's tag list (/system/etc/event-log-tags of the image
that wrote the log); the events are then printed with their names and decoded values, as
`logcat -b events` shows them, for example "boot_progress_start: 7775".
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
        yield sec, nsec, pid, tid, payload
        off += 20 + length


def load_tags(path):
    """Tag number -> name, from an event-log-tags file."""
    names = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 2 and parts[0].isdigit():
                names[int(parts[0])] = parts[1]
    return names


def event_value(data, off):
    """One typed value of an event: (text, offset after it)."""
    kind = data[off]
    off += 1
    if kind == 0:                                 # int
        return str(struct.unpack_from("<i", data, off)[0]), off + 4
    if kind == 1:                                 # long
        return str(struct.unpack_from("<q", data, off)[0]), off + 8
    if kind == 2:                                 # string
        n = struct.unpack_from("<I", data, off)[0]
        return data[off + 4:off + 4 + n].decode("utf-8", "replace"), off + 4 + n
    if kind == 3:                                 # list
        count = data[off]
        off += 1
        items = []
        for _ in range(count):
            text, off = event_value(data, off)
            items.append(text)
        return "[" + ",".join(items) + "]", off
    raise ValueError("unknown event value type %d" % kind)


def main():
    args = sys.argv[1:]
    events = "--events" in args
    if events:
        args.remove("--events")
    tags = None
    if "--tags" in args:
        i = args.index("--tags")
        if i + 1 >= len(args):
            sys.exit(__doc__)
        tags = load_tags(args[i + 1])
        del args[i:i + 2]
    files = args
    if not files:
        sys.exit(__doc__)

    # The dumps overlap: each holds the whole buffer as it was. An entry is taken as often as
    # the dump that holds the most copies of it has it, not once: this kernel's logger stamps
    # entries with the time of the last timer tick, so a program that writes the same line
    # twice within a tick leaves two entries that are equal in every byte.
    emitted = {}
    merged = []
    for path in files:
        with open(path, "rb") as f:
            data = f.read()
        here = {}
        for entry in entries(data):
            here[entry] = here.get(entry, 0) + 1
            if here[entry] > emitted.get(entry, 0):
                emitted[entry] = here[entry]
                merged.append(entry)
    merged.sort(key=lambda e: (e[0], e[1]))   # stable: equal times keep the order read

    out = sys.stdout
    if hasattr(out, "reconfigure"):
        out.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    for sec, nsec, pid, tid, payload in merged:
        stamp = time.strftime("%m-%d %H:%M:%S", time.gmtime(sec)) + ".%03d" % (nsec // 1000000)
        if events:
            tag = struct.unpack_from("<I", payload, 0)[0] if len(payload) >= 4 else -1
            if tags is None:
                print("%s %5d %5d E %d: %s" % (stamp, pid, tid, tag, payload[4:].hex()))
                continue
            try:
                text = event_value(payload, 4)[0] if len(payload) > 4 else ""
            except (ValueError, IndexError, struct.error):
                text = payload[4:].hex()
            print("%s %5d %5d I %s: %s" % (stamp, pid, tid, tags.get(tag, str(tag)), text))
            continue
        prio = PRIORITY[payload[0]] if payload and payload[0] < len(PRIORITY) else "?"
        rest = payload[1:]
        tag, _, msg = rest.partition(b"\0")
        msg = msg.rstrip(b"\0").decode("utf-8", "replace")
        tag = tag.decode("utf-8", "replace")
        lines = msg.split("\n")
        if len(lines) > 1 and lines[-1] == "":
            lines.pop()                           # a message ending in a newline, as logcat prints it
        for line in lines:
            print("%s %5d %5d %s %s: %s" % (stamp, pid, tid, prio, tag, line))


if __name__ == "__main__":
    main()
