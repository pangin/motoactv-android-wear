import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from w1_pair_evidence import ACTION, bond_results, confirmation, request_record

MAIN = "ACTIVITY com.google.android.apps.wearable.setup/com.google.android.clockwork.setup.MainActivity token"
ADDED = "\n  Added Fragments:\n    #0: PairConfirmFragment{example}"


class Evidence(unittest.TestCase):
    def test_filter_is_not_a_request(self):
        self.assertFalse(request_record("Action: " + ACTION))
        self.assertFalse(request_record("Intent { act=" + ACTION + "_OTHER }"))
        self.assertFalse(request_record("Intent { act=" + ACTION + " (has extras) }"))
        self.assertTrue(request_record("BroadcastRecord{example u0 " + ACTION + "}"))

        self.assertTrue(request_record("  Historical Broadcast foreground #3: BroadcastRecord{abc u0 " + ACTION + "}"))
        self.assertFalse(request_record("unrelated BroadcastRecord{example u0 " + ACTION + "}"))

    def test_fragment_scope(self):
        self.assertTrue(confirmation(MAIN + ADDED))
        self.assertFalse(confirmation(MAIN.replace("apps.wearable", "other") + ADDED))
        self.assertFalse(confirmation(MAIN))
        self.assertFalse(confirmation(MAIN.replace("com.google.android.apps", "bad.com.google.android.apps") + ADDED))
        self.assertFalse(confirmation("ACTIVITY other/.MainActivity token" + ADDED))
        self.assertFalse(confirmation(MAIN + "\nActive Fragments:\n#0: PairConfirmFragment{old}"))
        self.assertFalse(confirmation(MAIN + "\nAdded Fragments:\nBack Stack:\n#0: PairConfirmFragment{old}"))
        self.assertFalse(confirmation(MAIN + "\nACTIVITY other/.MainActivity token" + ADDED))

    def test_cli_does_not_echo_private_input(self):
        script = Path(__file__).resolve().parents[1] / "w1_pair_evidence.py"
        for mode, text, expected in [
            ("top", MAIN + ADDED + " private", "confirmation-added"),
            ("broadcasts", "Action: " + ACTION + " private", "unobserved"),
            ("bond", "bondStateChangeCallback: Status: 9 Address: private newState: 0", "ended-status-9"),
        ]:
            result = subprocess.run(
                [sys.executable, "-B", str(script), mode], input=text, text=True,
                capture_output=True, check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.stdout.strip(), expected)
            self.assertEqual(result.stderr, "")

    def test_only_transition_labels(self):
        self.assertEqual(list(bond_results("ignored bondStateChangeCallback: Status: 0 newState: 2")), [])
        self.assertEqual(list(bond_results("I/BluetoothBondStateMachine( 21): bondStateChangeCallback: Status: 0 newState: 1")), ["bonding"])
        lines = ["bondStateChangeCallback: Status: %s Address: synthetic newState: %s" % pair
                 for pair in [(0, 1), (9, 0), (0, 1), (0, 2), (11, 0)]]
        self.assertEqual(list(bond_results("\n".join(lines))),
                         ["bonding", "ended-status-9", "bonding", "bonded", "other-transition"])


if __name__ == "__main__":
    unittest.main()
