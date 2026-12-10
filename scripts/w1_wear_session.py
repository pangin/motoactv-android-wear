"""Tell whether the KGW42N watch has a live Wear session, from both of its ends.

The phone's WearableService prints a session as "<node id> [BTC]: <start>, ...". That line never
carries a name or an address. Those are in the ConnectionConfiguration with the same NodeId, so a
session is tied to the watch by: the address the watch reports over its own ADB connection, the
one enabled configuration with that address, and its NodeId on a Current line.

The watch's own WearableService refuses to dump on a user build. Its BluetoothServerService does
not. That server accepts one connection at a time, so one more success than disconnects means a
session is open on the watch.

A start time, a bond or one end alone is not a pass. No function returns or formats an
identifier: node ids and addresses are compared here and dropped.
"""
import re

CONFIG = re.compile(
    r"ConnectionConfiguration\[ Name=.*?, Address=([0-9A-Fa-f:]{17}), Type=(\w+), "
    r".*?\bEnabled=(true|false), .*?, NodeId=([^,\]\s]+)")
SESSION = re.compile(
    r"^\s*(Current|Old): (\S+) \[BTC\]: "
    r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}[+-]\d{4}), writes/reads \((\d+)/(\d+)\)")
ADDRESS = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")


class Phone:
    """One phone sample. status is ok, unavailable, no-target or ambiguous-target."""
    def __init__(self, status, current=None, reads=0, closed=(), others=0):
        self.status = status
        self.current = current          # start of the watch's live session
        self.reads = reads
        self.closed = frozenset(closed)  # starts of its ended sessions
        self.others = others            # live sessions of anything else


def phone(dump, watch_address):
    if not ADDRESS.fullmatch(watch_address or ""):
        raise ValueError("the watch's own address is required")
    if "WearableService" not in dump or "Connection Configurations" not in dump:
        return Phone("unavailable")
    owners = {}                          # node id -> addresses that claim it
    nodes = set()                        # node ids of the watch's enabled configuration
    for line in dump.splitlines():
        for address, kind, enabled, node in CONFIG.findall(line):
            if node == "null":
                continue
            owners.setdefault(node, set()).add(address.upper())
            if kind == "BTC" and enabled == "true" and address.upper() == watch_address.upper():
                nodes.add(node)
    if not nodes:
        return Phone("no-target")
    if len(nodes) != 1 or len(owners[next(iter(nodes))]) != 1:
        return Phone("ambiguous-target")
    node = nodes.pop()
    current, closed, others = {}, set(), 0
    for line in dump.splitlines():
        match = SESSION.match(line)
        if not match:
            continue
        state, owner, start, _, reads = match.groups()
        if owner != node:
            others += state == "Current"
        elif state == "Current":
            current[start] = int(reads)
        else:
            closed.add(start)
    if len(current) > 1:
        return Phone("ambiguous-target")
    start = next(iter(current), None)
    return Phone("ok", start, current.get(start, 0), closed, others)


def watch_server(dump):
    """open, closed or unobserved, from the watch's BluetoothServerService."""
    thread = re.search(r"^\s*BluetoothThread: (?!null\b).* shutdown=(true|false)\s*$", dump, re.M)
    good = re.search(r"^\s*Successfully connected: (\d+)\s*$", dump, re.M)
    bad = re.search(r"^\s*Disconnects: (\d+)\s*$", dump, re.M)
    if not (thread and good and bad):
        return "unobserved"
    return "open" if thread[1] == "false" and int(good[1]) - int(bad[1]) == 1 else "closed"


class Link:
    """Follow the watch's session across samples.

    verdict() is absent, flapping, phone-only or confirmed. confirmed needs one session, new since
    baseline, seen on the phone before and after the watch reported an open session of its own,
    over at least hold seconds, with data received beyond the first message.
    """
    def __init__(self, baseline, hold=8):
        self.baseline = baseline.closed | ({baseline.current} - {None})
        self.hold = hold
        self.start = self.first = self.watch_at = None
        self.phone_only = self.confirmed = self.live = False
        self.ended = set()

    def phone(self, now, sample):
        if sample.status != "ok":
            self.live = False
            return self.verdict()
        self.ended |= sample.closed - self.baseline
        start = sample.current if sample.current not in self.baseline else None
        if start != self.start:
            self.start, self.first, self.watch_at = start, now, None
        self.live = start is not None
        if self.live and now - self.first >= self.hold and sample.reads > 1:
            self.phone_only = True
            if self.watch_at is not None:
                self.confirmed = True
        return self.verdict()

    def watch(self, now, state):
        """Call only for the watch whose address the phone samples were matched against."""
        if state == "open" and self.live:
            self.watch_at = now
        elif state == "closed":
            self.watch_at = None

    def verdict(self):
        if self.confirmed:
            return "confirmed"
        if self.phone_only:
            return "phone-only"
        return "flapping" if len(self.ended) > 2 else "absent"
