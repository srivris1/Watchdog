"""Watchdog command line."""
import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from .policy import canonical
from .runner import daemon, demo, description, launch
from .store import Store


def main(argv=None):
    p = argparse.ArgumentParser(prog="watchdog", description="Local agent file activity review")
    sub = p.add_subparsers(dest="action", required=True)
    for name in ("run", "demo", "daemon"):
        a = sub.add_parser(name)
        if name != "daemon":
            a.add_argument("--collector", choices=["portable", "native"], default="portable")
        if name != "demo":
            a.add_argument("--root", type=Path, default=Path.cwd())
        a.add_argument("--allow", action="append", default=[])
        a.add_argument("--rules", type=Path)
        if name == "run":
            a.add_argument("--label")
            a.add_argument("command", nargs=argparse.REMAINDER)
        if name == "daemon":
            a.add_argument("--name", action="append", required=True, help="Exact executable basename")
    sub.add_parser("sessions")
    dash = sub.add_parser("dashboard")
    dash.add_argument("--port", default=8765, type=int)
    dash.add_argument("--open", action="store_true")
    for name in ("report", "export", "compare"):
        a = sub.add_parser(name)
        a.add_argument("session", nargs="?", default="latest")
        if name == "report":
            a.add_argument("--alerts", action="store_true")
        if name == "compare":
            a.add_argument("--declared", required=True, type=Path, help="Text file, one path per line")
    args = p.parse_args(argv)
    try:
        if args.action == "run":
            cmd = args.command
            if cmd and cmd[0] == "--":
                cmd = cmd[1:]
            if not cmd:
                p.error("Supply a command after --")
            return launch(cmd, root=args.root, allow=args.allow, rules=args.rules,
                          label=args.label, collector=args.collector)[0]
        if args.action == "demo":
            return demo(collector=args.collector, allow=args.allow, rules=args.rules)[0]
        if args.action == "daemon":
            daemon(args.name, args.root.resolve(), allow=args.allow, rules=args.rules)
        if args.action == "dashboard":
            from .server import serve
            return serve(args.port, args.open)
        db = Store()
        try:
            if args.action == "sessions":
                for s in db.sessions():
                    print(s["id"], s["label"], s["collector"], s["total"], "events", s["high"], "high")
                return 0
            s = db.session(args.session)
            if args.action == "export":
                if hasattr(sys.stdout, "reconfigure"):
                    sys.stdout.reconfigure(encoding="utf8")
                db.export(s, sys.stdout)
            elif args.action == "compare":
                declared = {str(canonical(Path(s["root"]) / item.strip())) for item in
                            args.declared.read_text(encoding="utf8").splitlines() if item.strip()}
                observed = {e["path"] for e in db.events(s["id"])}
                print(json.dumps({"observed_only": sorted(observed-declared),
                                  "declared_only": sorted(declared-observed),
                                  "matched": sorted(observed & declared)}, indent=2))
            else:
                print(s["label"], s["id"], s["collector"], s["root"])
                for e in db.events(s["id"]):
                    if not args.alerts or e["level"] != "info":
                        print(description(e))
                print(f'{s["total"]} events, {s["high"]} high, {s["review"]} for review')
        finally:
            db.close()
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"Watchdog: {exc}", file=sys.stderr)
        return 2
    return 0
