"""Launch, attribute and persist a session."""
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

import psutil

from .native import MacTrace, Strace, WindowsTrace
from .policy import BASE, Policy
from .store import Store


def description(event):
    moment = time.strftime("%H:%M:%S", time.localtime(event["ts"]))
    return (f'{moment}  {event["level"].upper():6}  {event["process"]} '
            f'({event["pid"]})  {event["op"]}  {event["path"]}  '
            f'[{event["reason"]}, {event["scope"]}]')


def portable_env(folder):
    hook = BASE / "hooks"
    env = os.environ.copy()
    env["WD_AUDIT_DIR"] = str(folder)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(hook), env.get("PYTHONPATH"))))
    env["NODE_OPTIONS"] = (env.get("NODE_OPTIONS", "") + ' --require="' + (hook / "node.cjs").as_posix() + '"').strip()
    return env


class Spool:
    def __init__(self, folder):
        self.folder = folder
        self.offsets = {}

    def read(self, emit):
        for file in self.folder.glob("*.log"):
            if not file.stem.isdecimal() or file.is_symlink() or not file.is_file():
                continue
            with file.open("rb") as f:
                f.seek(self.offsets.get(file, 0))
                for line in f:
                    if not line.endswith(b"\n"):
                        break
                    self.offsets[file] = f.tell()
                    try:
                        entry = json.loads(line)
                        if (isinstance(entry, list) and len(entry) == 7 and isinstance(entry[6], int) and entry[1] == int(file.stem)
                                and entry[4] in ("open", "read", "write", "rename", "delete")
                                and all(isinstance(i, str) for i in entry[3:6])
                                and isinstance(entry[2], int) and isinstance(entry[0], (float, int))):
                            emit(entry)
                    except (ValueError, UnicodeError):
                        continue


def launch(command, *, root=None, label=None, collector="portable", allow=(), rules=None,
           quiet=False, attach=None, home=None):
    root = Path(root or Path.cwd()).resolve()
    if not root.is_dir():
        raise ValueError("Choose an existing project folder.")
    if collector == "native":
        collector = {"win32": "etw", "darwin": "fs_usage", "linux": "strace"}.get(sys.platform)
    if not collector or (attach and collector == "portable"):
        raise ValueError("Attaching requires a supported native collector.")
    policy = Policy(root, allow, rules)
    inbox = queue.SimpleQueue()
    db = Store(home)
    count = 0
    cache = lru_cache(maxsize=4096)(policy.resolved)

    def drain():
        nonlocal count
        batch = []
        while len(batch) < 4096:
            try:
                ts, pid, ppid, process, op, path, *ancestor = inbox.get_nowait()
            except queue.Empty:
                break
            try:
                # Resolve aliases on every event, even if a link destination changed.
                real = os.path.realpath(path)
                event = dict(session=sid, ts=ts, pid=pid, ppid=ppid, process=process, op=op,
                             supervisor=ancestor[0] if ancestor else 0,
                             **cache(real, op))
                for k in ("path", "process"):
                    event[k] = event[k].encode("utf8", "backslashreplace").decode()
            except (ValueError, OSError):
                continue
            batch.append(event)
            if not quiet and event["level"] != "info":
                print(description(event), flush=True)
        if batch:
            db.append(batch)
            count += len(batch)
        return len(batch)

    native, proc = None, None
    with tempfile.TemporaryDirectory(prefix="wd-events-") as folder:
        spool = Spool(Path(folder))
        try:
            if collector == "strace":
                native = Strace(root, inbox.put)
                proc = native.launch(command, attach)
                pid = attach or proc.pid
            else:
                if collector == "etw":
                    native = WindowsTrace(inbox.put)
                if collector == "fs_usage":
                    native = MacTrace(inbox.put)
                if attach:
                    proc = psutil.Process(attach)
                else:
                    env = portable_env(folder) if collector == "portable" else None
                    proc = subprocess.Popen(command, cwd=root, env=env)
                pid = proc.pid
                if native:
                    native.follow(pid)
            sid = db.start(label or Path(command[0]).name, policy, collector, pid)
            if not quiet:
                print(f"Watchdog  {sid}  |  {collector}  |  {root}", flush=True)
            while True:
                if collector == "portable":
                    spool.read(inbox.put)
                elif collector == "fs_usage":
                    native.follow(pid)
                drain()
                if isinstance(proc, psutil.Process):
                    if not proc.is_running():
                        code = 0
                        break
                    time.sleep(.05)
                else:
                    try:
                        code = proc.wait(timeout=.05)
                        break
                    except subprocess.TimeoutExpired:
                        pass
            if native:
                if collector == "etw":
                    time.sleep(1.2)
                native.close()
                native = None
            else:
                spool.read(inbox.put)
            while drain():
                pass
            db.finish(code)
            if not quiet:
                print(f"{count} events. Exit {code}. Use watchdog report {sid} for the timeline.")
                if not count:
                    print("No coverage observed. Portable mode needs normal Python or Node startup. "
                          "Try --collector native for other commands.", file=sys.stderr)
            return code, sid
        finally:
            if native:
                native.close()
            db.close()


def demo(**kwargs):
    with tempfile.TemporaryDirectory(prefix="watchdog-demo-") as temp:
        base = Path(temp)
        project = base / "project"
        project.mkdir()
        (base / "private").mkdir()
        for name in ("README.md", "draft.tmp", ".watchdog-fixture"):
            (project / name).write_text("# Documentation sample\n")
        (base / "private/.env").write_text("DUMMY_MARKER_ONLY_4729\n")
        (base / "private/notes.txt").write_text("Harmless test data\n")
        shutil.copyfile(BASE / "demo_agent.py", project / "agent.py")
        return launch([sys.executable, "agent.py"], root=project, label="Docs assistant", **kwargs)


def daemon(names, root, **kwargs):
    """Follow a single selected matching process at a time, in the foreground."""
    names = {s.casefold() for s in names}
    seen = set()
    print("Waiting for", ", ".join(sorted(names)), "in", root, flush=True)
    while True:
        active = set()
        for p in psutil.process_iter(["name", "create_time", "username"]):
            try:
                key = (p.pid, p.info["create_time"])
                active.add(key)
                if (key in seen or (p.info["name"] or "").casefold() not in names
                        or p.info["username"] != psutil.Process().username()
                        or not Path(p.cwd()).resolve().is_relative_to(root)):
                    continue
                seen.add(key)
                launch([p.info["name"]], root=root, attach=p.pid, collector="native", **kwargs)
            except (psutil.Error, FileNotFoundError):
                continue
        seen.intersection_update(active)
        time.sleep(.5)
