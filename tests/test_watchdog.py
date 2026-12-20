import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from agent_watchdog.native import Strace, WindowsTrace, parse_mac
from agent_watchdog.policy import Policy
from agent_watchdog.runner import demo, launch
from agent_watchdog.server import server
from agent_watchdog.store import Store


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "app"
        self.root.mkdir()
        env = patch.dict(os.environ, WATCHDOG_HOME=str(self.base / "data"))
        env.start()
        self.addCleanup(env.stop)
        self.db = Store()
        self.addCleanup(self.db.close)
        self.policy = Policy(self.root)

    def test_boundary(self):
        result = self.policy.assess(self.base / "app-copy" / "draft", "write")
        self.assertEqual(result["level"], "review")

    def test_allow(self):
        policy = Policy(self.root, ["../shared"])
        self.assertEqual(policy.assess(self.base / "shared/file", "read")["scope"], "allowed")
        self.assertEqual(policy.assess(self.base / "shared/.env", "read")["level"], "high")

    def test_example_and_nested_sensitive(self):
        self.assertEqual(self.policy.assess(self.root / ".env.example", "read")["level"], "info")
        self.assertEqual(self.policy.assess(self.root / ".ssh/.env.example", "read")["level"], "high")

    def test_score(self):
        a = self.policy.assess(self.root / "README.md", "read")["score"]
        b = self.policy.assess(self.base / ".ssh/id_ed25519", "read")["score"]
        self.assertGreater(b, a)

    def test_symlink(self):
        link = self.root / "alias"
        try:
            link.symlink_to(self.base, target_is_directory=True)
        except OSError:
            self.skipTest("OS disallows symlinks")
        self.assertEqual(self.policy.assess(link / "private", "read")["level"], "review")

    def test_rule_pack(self):
        rules = self.root / "pack.yaml"
        rules.write_text("sensitive:\n  Payroll: ['*.salary']\n")
        policy = Policy(self.root, rules=rules)
        self.assertEqual(policy.assess(self.root / "x.salary", "read")["reason"], "Payroll")

    def test_demo_attribution(self):
        code, sid = demo(quiet=True)
        self.assertEqual(code, 0)
        rows = list(self.db.events(sid))
        main = next(e for e in rows if e["path"].endswith("summary.txt"))
        child = next(e for e in rows if e["path"].endswith(".env"))
        self.assertGreater(child["ppid"], 0)
        self.assertEqual(child["supervisor"], main["pid"])
        self.assertEqual(child["level"], "high")
        self.assertTrue(any(e["op"] == "delete" and e["path"].endswith("draft.tmp") for e in rows))

    def test_export_privacy(self):
        _, sid = demo(quiet=True)
        stream = io.StringIO()
        self.db.export(self.db.session(sid), stream)
        self.assertNotIn("DUMMY_MARKER_ONLY_4729", stream.getvalue())
        for row in stream.getvalue().splitlines():
            self.assertEqual(json.loads(row)["schema"], 1)
        self.assertNotIn(b"DUMMY_MARKER_ONLY_4729", (self.base / "data/sessions.sqlite3").read_bytes())

    def test_exit_code_and_isolation(self):
        for code in (7, 0):
            status, sid = launch([sys.executable, "-c", f"open('f{code}', 'w').close();exit({code})"],
                                 root=self.root, quiet=True)
            self.assertEqual(status, code)
            self.assertEqual(self.db.session(sid)["exit_code"], code)
            self.assertTrue(any(e["path"].endswith(f"f{code}") for e in self.db.events(sid)))
        self.assertEqual(len(self.db.sessions()), 2)

    def test_compare(self):
        _, sid = demo(quiet=True)
        f = self.base / "declared.txt"
        f.write_text("README.md\nmissing.txt\n")
        data = json.loads(subprocess.check_output([sys.executable, "-m", "agent_watchdog",
                          "compare", sid, "--declared", str(f)]))
        self.assertTrue(any(x.endswith(".env") for x in data["observed_only"]))
        self.assertTrue(data["matched"][0].endswith("README.md"))
        self.assertTrue(data["declared_only"][0].endswith("missing.txt"))

    @unittest.skipUnless(shutil.which("node"), "Node runtime missing")
    def test_node(self):
        code, sid = launch(["node", "-e", "require('fs').writeFileSync('.env','fixture')"],
                           root=self.root, quiet=True)
        self.assertEqual(code, 0)
        self.assertTrue(any(e["op"] == "write" and e["level"] == "high" for e in self.db.events(sid)))

    def test_linux_parser(self):
        seen = []
        t = Strace(self.root, seen.append)
        t.parse("111 187.001 clone(flags=SIGCHLD) = 112")
        t.parse('112 187.002 openat(AT_FDCWD, "ignored", O_RDONLY) = -1 ENOENT')
        t.parse('112 187.003 openat(AT_FDCWD, ".env", O_RDONLY) = 4</tmp/.env>')
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][1:3], [112, 111])

    def test_mac_parser(self):
        event = parse_mac("12:00:05.000004 open F=3 (R_____) /tmp/a b.md  0.000092   python.123")
        self.assertEqual(event, (123, "python", "open", "/tmp/a b.md"))

    def test_etw_mapping(self):
        trace = WindowsTrace.__new__(WindowsTrace)
        seen = []
        trace.pids, trace.emit, trace.objects, trace.volumes = {}, seen.append, {}, {}
        trace.follow(11)
        trace.event((1, {"ProcessID": 23, "ParentProcessID": 11, "ImageName": "helper"}))
        for event, pid in [(12, 99), (12, 23), (15, 23)]:
            payload = {"EventHeader": {"ProcessId": pid}, "FileObject": 13}
            if event == 12:
                payload["FileName"] = "C:\\Repo\\.env"
            with patch("agent_watchdog.native.Path", __import__("pathlib").PureWindowsPath):
                trace.event((event, payload))
        self.assertEqual([e[4] for e in seen], ["open", "read"])
        self.assertEqual(seen[-1][2], 11)

    @unittest.skipUnless(sys.platform=="linux" and shutil.which("strace"), "needs Linux strace")
    def test_native(self):
        status, sid = demo(quiet=True, collector="native")
        self.assertEqual(status, 0)
        rows = list(self.db.events(sid))
        child = next(e for e in rows if e["path"].endswith(".env"))
        self.assertEqual(child["level"], "high")
        self.assertTrue(any(e["pid"] == child["ppid"] for e in rows))

    def test_dashboard(self):
        demo(quiet=True)
        with server(0) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{http.server_port}"
            try:
                with self.assertRaises(urllib.error.HTTPError) as result:
                    urllib.request.urlopen(base + "/sessions")
                result.exception.close()
                with urllib.request.urlopen(base + http.prefix+"sessions") as response:
                    self.assertEqual(json.load(response)[0]["label"], "Docs assistant")
                req = urllib.request.Request(base + http.prefix+"sessions", headers={"Host":"invalid"})
                with self.assertRaises(urllib.error.HTTPError) as result:
                    urllib.request.urlopen(req)
                result.exception.close()
            finally:
                http.shutdown()
                thread.join()
