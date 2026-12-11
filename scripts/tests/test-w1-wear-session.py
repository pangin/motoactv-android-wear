import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from w1_wear_session import Link, Phone, phone, watch_server

# The documentation range of IEEE addresses and made-up node ids, in the format of Wear OS 2.66.
WATCH, OTHER = "00:00:5E:00:53:01", "00:00:5E:00:53:02"
NODE, NODE2 = "11111111-0000-4000-8000-000000000001", "22222222-0000-4000-8000-000000000002"
S1, S2 = "2026-12-10 15:32:31.913+0900", "2026-12-10 14:44:07.585+0900"


def config(address=WATCH, node=NODE, enabled="true", kind="BTC", name="MOTOACTV 0000"):
    return ("        Config: ConnectionConfiguration[ Name=%s, Address=%s, Type=%s, Role=1, Enabled=%s, "
            "IsConnected=false, PeerNodeId=null, BtlePriority=true, NodeId=%s, PackageName=x]"
            % (name, address, kind, enabled, node))


def session(state="Current", node=NODE, start=S1, reads=31, tail=""):
    return ("        %s: %s [BTC]: %s, writes/reads (58/%d), bytes (80932/2924), duration 00:03%s"
            % (state, node, start, reads, tail))


def dump(*rows):
    return "\n".join(("SERVICE com.google.android.gms/.wearable.service.WearableService x pid=1",
                      "      Connection Configurations: ") + rows)


SERVER = """SERVICE com.google.android.gms/.wearable.node.bluetooth.BluetoothServerService x pid=1
  Client:
    First started: 2026-12-10 15:28:30+0900
    BluetoothThread: Thread[WearableBtServerThread,5,main] shutdown=%s
    ---- bt connection health ----
    --- Logic driven events ----------
      Connection attempts: %d
      Successfully connected: %d
      Disconnects: %d
"""


class PhoneEnd(unittest.TestCase):
    def test_session_line_has_neither_name_nor_address(self):
        # What the old observer asked of one line, and why it could never pass.
        self.assertNotIn("MOTOACTV", session())
        self.assertNotIn(WATCH, session())
        sample = phone(dump(session(), config()), WATCH)
        self.assertEqual((sample.status, sample.current, sample.reads), ("ok", S1, 31))

    def test_another_nodes_session_is_not_the_watch(self):
        sample = phone(dump(session(node=NODE2), config()), WATCH)
        self.assertIsNone(sample.current)
        self.assertEqual(sample.others, 1)

    def test_configuration_must_be_the_watchs_own(self):
        for row in (config(address=OTHER), config(enabled="false"), config(kind="BLE"),
                    config(node="null")):
            self.assertEqual(phone(dump(session(), row), WATCH).status, "no-target")
        # The name alone never decides.
        self.assertEqual(phone(dump(session(), config(name="Renamed")), WATCH).current, S1)

    def test_shared_or_second_node_id_is_ambiguous(self):
        self.assertEqual(phone(dump(session(), config(), config(address=OTHER)), WATCH).status,
                         "ambiguous-target")
        self.assertEqual(phone(dump(session(), config(), config(node=NODE2)), WATCH).status,
                         "ambiguous-target")
        # The same configuration is printed three times in a real dump.
        self.assertEqual(phone(dump(session(), config(), config()), WATCH).status, "ok")

    def test_closed_sessions_and_other_transports(self):
        sample = phone(dump(session("Old", tail=", Close reason: CLOSE_REASON_STUCK"),
                            session().replace("[BTC]", "[CLOUD]"), config()), WATCH)
        self.assertIsNone(sample.current)
        self.assertEqual(sample.closed, {S1})

    def test_unusable_input(self):
        self.assertEqual(phone("No services match", WATCH).status, "unavailable")
        with self.assertRaises(ValueError):
            phone(dump(), "")

    def test_no_identifier_leaves(self):
        shown = repr(vars(phone(dump(session(), config()), WATCH)))
        for private in (WATCH, NODE, "MOTOACTV"):
            self.assertNotIn(private, shown)


class WatchEnd(unittest.TestCase):
    def test_states(self):
        self.assertEqual(watch_server(SERVER % ("false", 3, 3, 2)), "open")
        self.assertEqual(watch_server(SERVER % ("false", 4, 3, 3)), "closed")
        self.assertEqual(watch_server(SERVER % ("true", 3, 3, 2)), "closed")
        self.assertEqual(watch_server((SERVER % ("false", 1, 1, 0)).replace(
            "Thread[WearableBtServerThread,5,main]", "null")), "unobserved")
        self.assertEqual(watch_server("No services match"), "unobserved")


class BothEnds(unittest.TestCase):
    def sample(self, start=S1, reads=31, closed=()):
        return Phone("ok", start, reads, closed)

    def test_confirmed_needs_both_ends(self):
        link = Link(Phone("ok"))
        link.phone(0, self.sample(reads=5))
        self.assertEqual(link.phone(9, self.sample()), "phone-only")
        link.watch(10, "unobserved")
        self.assertEqual(link.phone(12, self.sample()), "phone-only")
        link.watch(13, "open")
        self.assertEqual(link.verdict(), "phone-only")      # until the phone says so again
        self.assertEqual(link.phone(14, self.sample()), "confirmed")

    def test_the_watch_alone_or_a_bygone_session_is_nothing(self):
        link = Link(Phone("ok"))
        link.watch(0, "open")
        self.assertEqual(link.phone(20, self.sample(start=None)), "absent")
        self.assertEqual(Link(self.sample()).phone(60, self.sample()), "absent")
        self.assertEqual(Link(Phone("ok", closed={S1})).phone(60, self.sample()), "absent")

    def test_a_new_session_starts_over(self):
        link = Link(Phone("ok"))
        link.phone(0, self.sample())
        link.watch(1, "open")
        self.assertEqual(link.phone(9, self.sample(start=S2)), "absent")
        self.assertEqual(link.phone(18, self.sample(start=S2)), "phone-only")

    def test_watch_closing_takes_its_word_back(self):
        link = Link(Phone("ok"))
        link.phone(0, self.sample())
        link.watch(1, "open")
        link.watch(2, "closed")
        self.assertEqual(link.phone(9, self.sample()), "phone-only")

    def test_one_message_sessions_are_flapping(self):
        # The second relink run: 39 sessions of one read each in two and a half minutes.
        link, closed = Link(Phone("ok")), set()
        for i in range(10):
            start = "2026-12-10 15:00:%02d.000+0900" % i
            link.phone(i * 2, self.sample(start, 1, set(closed)))
            link.watch(i * 2, "open")
            closed.add(start)
        self.assertEqual(link.verdict(), "flapping")
        link.phone(30, self.sample(S2, 1, closed))
        link.watch(31, "open")
        self.assertEqual(link.phone(45, self.sample(S2, 1, closed)), "flapping")


if __name__ == "__main__":
    unittest.main()
