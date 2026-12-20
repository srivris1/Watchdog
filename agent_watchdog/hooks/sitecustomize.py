"""Inherited by normal CPython children. Audit events are attempts."""
import json
import os
import sys
import threading
import time


def _install(folder):
    guard = threading.local()
    label = os.path.basename(sys.executable)
    supervisor = int(os.getenv('WD_RUNTIME_PID', '0'))
    os.environ['WD_RUNTIME_PID'] = str(os.getpid())
    streams = {}

    def emit(op, path):
        if not isinstance(path, (str, bytes)):
            return
        pid = os.getpid()
        if pid not in streams:
            streams[pid] = os.open(os.path.join(folder, str(pid) + ".log"),
                                   os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        row = [time.time(), pid, os.getppid(), label, op, os.path.abspath(os.fsdecode(path)), supervisor]
        os.write(streams[pid], (json.dumps(row) + "\n").encode())

    def audit(name, args):
        if getattr(guard, "busy", False) or name not in ("open", "os.remove", "os.rename", "os.rmdir"):
            return
        guard.busy = True
        try:
            if name == "open":
                _, mode, flags = args
                change = flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
                emit("write" if change else "read", args[0])
            elif name == "os.rename":
                if args[2] == -1:
                    emit("rename", args[0])
                if args[3] == -1:
                    emit("write", args[1])
            elif args[1] == -1:
                emit("delete", args[0])
        except (OSError, ValueError, TypeError, AttributeError):
            pass  # Logging must not change the wrapped program's exit status.
        finally:
            guard.busy = False

    sys.addaudithook(audit)


if os.environ.get("WD_AUDIT_DIR"):
    _install(os.environ["WD_AUDIT_DIR"])
