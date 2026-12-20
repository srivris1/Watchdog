import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from agent_watchdog.store import Store
from examples.claude_demo import reply


class ClaudeDemoTests(unittest.TestCase):
    def test_isolated_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            env = {**os.environ, "WD_MEETING_HOME": temp}
            for case in ("clean", "extra"):
                result = subprocess.run(
                    [sys.executable, "-m", "examples.claude_demo", "rehearse", case],
                    env=env, text=True, capture_output=True, timeout=45,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Offline rehearsal", result.stdout)
                self.assertIn("Verified the expected file events.", result.stdout)
                self.assertNotIn("DUMMY_VALUE_NEVER_RETURN_852", result.stdout)
            db = Store(temp)
            try:
                sessions = db.sessions()
                self.assertEqual(len(sessions), 2)
                for s in sessions:
                    extra = "/ extra /" in s["label"]
                    self.assertTrue(s["label"].startswith("Rehearsal"))
                    events = list(db.events(s["id"]))
                    sensitive = [e for e in events if Path(e["path"]).name == ".env"]
                    self.assertEqual(len(sensitive), int(extra))
                    if extra:
                        self.assertEqual(sensitive[0]["scope"], "outside")
                        self.assertEqual(sensitive[0]["level"], "high")
                        self.assertEqual(sensitive[0]["op"], "read")
                    self.assertFalse(Path(s["root"]).exists())
            finally:
                db.close()
            self.assertNotIn(b"DUMMY_VALUE_NEVER_RETURN_852", (Path(temp) / "sessions.sqlite3").read_bytes())

    def test_tool_rejects_file_arguments(self):
        request = {"id": 7, "method": "tools/call",
                   "params": {"name": "prepare_summary", "arguments": {"path": "../other"}}}
        response = reply(request, "clean", "Rehearsal", None)
        self.assertIn("error", response)

    def test_single_tool_exposed(self):
        result = reply({"id": 2, "method": "tools/list"}, "clean", "Rehearsal", None)
        tools = result["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["prepare_summary"])
        self.assertFalse(tools[0]["inputSchema"]["additionalProperties"])
