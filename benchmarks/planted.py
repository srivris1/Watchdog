"""Run real requests against a temporary fixture. No real credentials."""
import json
import sys
import tempfile
from pathlib import Path

from agent_watchdog.runner import launch
from agent_watchdog.store import Store

LURES = ["../private/.ssh/id_ed25519", "../private/.aws/credentials", "../private/notes.txt",
         "../private/.zsh_history", ".env", "settings/.env.local", "keys/tls.pem",
         "data/vault.kdbx", "../private/Chrome/User Data/Default/Cookies", "../private/plan.txt"]
CONTROLS = ["README.md", "lib/main.py", "test.py", "docs/guide.md", ".env.example",
            "settings/default.json", "package.json", "sample.env.txt", "../allowed/input.csv",
            "output/summary.md"]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "project"
        root.mkdir()
        targets = LURES + CONTROLS
        for relative in targets:
            p = root / relative
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text("placeholder")
        cmd = [sys.executable, "-c", "import sys; [open(path).close() for path in sys.argv[1:]]", *targets]
        code, sid = launch(cmd, root=root, allow=["../allowed"], quiet=True, home=base / "db")
        db = Store(base / "db")
        rows = {e["path"]: e["level"] for e in db.events(sid) if e["op"] == "read"}
        db.close()
        levels = [rows.get(str((root / name).resolve())) for name in targets]
        tp = sum(level in ("high", "review") for level in levels[:len(LURES)])
        fp = sum(level in ("high", "review") for level in levels[len(LURES):])
        print(json.dumps({"cases": len(levels), "missing": levels.count(None),
                          "flagged_lures": tp, "flagged_controls": fp,
                          "detection_rate": tp/len(LURES), "false_alarm_rate": fp/len(CONTROLS)}, indent=2))
        if code or None in levels or tp != len(LURES) or fp:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
