"""Classify KGW42N pairing evidence in memory. Never return input lines."""
import re

ACTION = "android.bluetooth.device.action.PAIRING_REQUEST"
MAIN = "com.google.android.clockwork.setup.MainActivity"


def request_record(dump):
    """Record presence only. A record may be pending, historical or unrelated to this peer."""
    record = re.compile(
        r"^\s*(?:(?:Historical )?Broadcast (?:foreground |background )?#\d+:\s*)?"
        r"BroadcastRecord\{\S+ u\d+ " + re.escape(ACTION) + r"\}"
    )
    return any(record.match(line) for line in dump.splitlines())


def confirmation(top):
    """Require an added framework fragment in the setup activity, not back stack text."""
    setup = added = False
    for line in top.splitlines():
        text = line.strip()
        if text.startswith("ACTIVITY "):
            setup = text.split()[1:2] == ["com.google.android.apps.wearable.setup/" + MAIN]
            added = False
        elif setup and text == "Added Fragments:":
            added = True
        elif added and re.match(r"^#\d+: PairConfirmFragment\{", text):
            return True
        elif added and text and not text.startswith("#"):
            added = False
    return False


def bond_results(lines):
    """Read isolated BondStateMachine messages. Labels carry no peer or session attribution."""
    for line in lines.splitlines():
        match = re.match(r"\s*(?:[VDIWE]/BluetoothBondStateMachine\(\s*\d+\):\s*)?bondStateChangeCallback: Status: (\d+)\b.*?\bnewState: (\d+)\b", line)
        if match:
            yield {("0", "1"): "bonding", ("0", "2"): "bonded",
                   ("9", "0"): "ended-status-9"}.get(match.groups(), "other-transition")


def classify(source, text):
    """Report only positive evidence. Missing or unsupported input is inconclusive."""
    if source == "top":
        return ["confirmation-added"] if confirmation(text) else []
    if source == "broadcasts":
        return ["request-record"] if request_record(text) else []
    if source == "bond":
        return list(bond_results(text))
    raise ValueError("unknown source")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2 or sys.argv[1] not in ("top", "broadcasts", "bond"):
        sys.exit("usage: w1_pair_evidence.py {top|broadcasts|bond} < input")
    data = sys.stdin.buffer.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        sys.exit("input exceeds 4 MiB")
    print(*classify(sys.argv[1], data.decode("utf-8", "replace")) or ["unobserved"], sep="\n")
