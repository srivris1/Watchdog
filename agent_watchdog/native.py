"""Optional operating-system collectors. All produce metadata records only."""
import ast
import ctypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

import psutil


class Strace:
    """Trace a command tree without collecting read buffers or exec arguments."""
    def __init__(self, root, emit):
        self.root, self.emit = root, emit
        self.parents, self.cwd, self.partial = {}, {}, {}
        self.pid = None

    def parse(self, line):
        m = re.match(r"\s*(\d+)\s+([\d.]+)\s+(.*)", line)
        if not m:
            return
        pid, stamp, call = int(m[1]), float(m[2]), m[3]
        self.pid = self.pid or pid
        if call.endswith("<unfinished ...>"):
            self.partial[pid] = call.split("<unfinished")[0]
            return
        if call.startswith("<..."):
            call = self.partial.pop(pid, "") + call.partition("resumed>")[2]
        args, sep, ret = call.rpartition(" = ")
        if not sep or not ret[0].isdigit():
            return
        op = args.split("(")[0]
        if op in ("fork", "vfork", "clone", "clone3"):
            child = int(ret.split()[0])
            self.parents[child] = pid
            self.cwd[child] = self.cwd.get(pid, self.root)
            return
        strings = re.findall(r'"(?:[^"\\]|\\.)*"', args)
        if not strings:
            return
        base = self.cwd.get(pid, self.root)
        paths = [base / os.fsdecode(ast.literal_eval("b" + s)) for s in strings]
        if op == "chdir":
            self.cwd[pid] = paths[0]
            return
        if op.startswith("open"):
            if "O_DIRECTORY" in args or "O_PATH" in args:
                return
            resolved = re.match(r"\d+<(/.*)>", ret)
            if resolved:
                paths[0] = Path(resolved[1])
            action = "write" if re.search("O_WRONLY|O_RDWR|O_CREAT|O_TRUNC|O_APPEND", args) else "read"
        elif op.startswith("unlink") or op == "rmdir":
            action = "delete"
        elif op.startswith("rename"):
            action = "rename"
        else:
            return
        for i, p in enumerate(paths[:2]):
            self.emit([stamp, pid, self.parents.get(pid, 0), "traced", action if not i else "write", str(p)])

    def launch(self, command, attach=None):
        if not shutil.which("strace"):
            raise ValueError("Install strace or choose --collector portable.")
        read_fd, write_fd = os.pipe()
        args = ["strace", "-f", "-qq", "-ttt", "-y", "-s", "4096", "-e",
                "trace=open,openat,openat2,unlink,unlinkat,rmdir,rename,renameat,renameat2,chdir,clone,clone3,fork,vfork",
                "-o", f"/proc/self/fd/{write_fd}"]
        args += ["-p", str(attach)] if attach else ["--", *command]
        try:
            self.proc = subprocess.Popen(args, pass_fds=(write_fd,), cwd=self.root)
        except BaseException:
            os.close(read_fd)
            raise
        finally:
            os.close(write_fd)

        def read():
            with os.fdopen(read_fd, encoding="utf8", errors="replace") as stream:
                for line in stream:
                    try:
                        self.parse(line.strip())
                    except (SyntaxError, ValueError, IndexError):
                        continue

        self.thread = threading.Thread(target=read, daemon=True)
        self.thread.start()
        return self.proc

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
        self.thread.join(2)


def parse_mac(line):
    # fs_usage -w -f filesys prints operation, path, elapsed time and command.pid.
    m = re.search(r"\s(open(?:at)?|unlink(?:at)?|rename(?:at)?|WrData|RdData|write|read)\s+(.*?)"
                  r"(/.+?)\s+\d+\.\d+\s+(?:W\s+)?(.+?)\.(\d+)\s*$", line)
    if not m:
        return None
    op, fields, path, label, pid = m.groups()
    if op.startswith("open"):
        action = "write" if re.search(r"\([^)]*[WCA]", fields) else "open"
    else:
        action = {"unlink": "delete", "unlinkat": "delete", "WrData": "write",
                  "RdData": "read", "renameat": "rename"}.get(op, op)
    return int(pid), label, action, path


class MacTrace:
    def __init__(self, emit):
        self.emit, self.pids = emit, {}
        self.proc = subprocess.Popen(["sudo", "-n", "/usr/bin/fs_usage", "-w", "-f", "filesys"],
                                     stdout=subprocess.PIPE, text=True, errors="replace")
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()
        time.sleep(.2)
        if self.proc.poll() is not None:
            raise ValueError("fs_usage unavailable. Authorize sudo first or choose portable.")

    def read(self):
        for line in self.proc.stdout:
            hit = parse_mac(line)
            if hit and hit[0] in self.pids:
                pid, name, op, path = hit
                self.emit([time.time(), pid, self.pids[pid], name, op, path])

    def follow(self, pid):
        try:
            p = psutil.Process(pid)
            self.pids = {q.pid: q.ppid() for q in [p, *p.children(recursive=True)]}
        except psutil.Error:
            pass

    def close(self):
        if self.proc.poll() is None:
            subprocess.run(["sudo", "-n", "/bin/kill", "-INT", str(self.proc.pid)], check=False)
        self.thread.join(2)
        self.proc.stdout.close()


class WindowsTrace:
    """Consume Microsoft kernel file and process providers in real time."""
    def __init__(self, emit):
        if not ctypes.windll.shell32.IsUserAnAdmin():
            raise ValueError("ETW needs an administrator console. Use portable for normal Python or Node runs.")
        try:
            import etw
        except ImportError as exc:
            raise ValueError('Install the Windows extra with pip install ".[windows]"') from exc
        self.emit, self.pids, self.objects = emit, {}, OrderedDict()
        self.volumes = {}
        for drive in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            buf = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.kernel32.QueryDosDeviceW(drive + ":", buf, 1024):
                self.volumes[buf.value] = drive + ":"
        providers = [
            etw.ProviderInfo("Microsoft-Windows-Kernel-Process",
                             etw.GUID("{22FB2CD6-0E7B-422B-A0C7-2FAD1FD0E716}"), any_keywords=0x10),
            etw.ProviderInfo("Microsoft-Windows-Kernel-File",
                             etw.GUID("{EDD08927-9CC4-4E65-B970-C2560FB5C289}"), level=5, any_keywords=0x1FB0)]
        self.trace = etw.ETW(session_name="Watchdog-" + str(os.getpid()), providers=providers,
                             event_callback=self.event, event_id_filters=[1, 2, 12, 14, 15, 16, 18, 26, 27, 30],
                             ignore_exists_error=False)
        self.trace.start()

    def follow(self, pid):
        self.pids.setdefault(pid, (0, "agent"))

    def event(self, pair):
        event, data = pair
        if event in (1, 2):
            pid = int(data.get("ProcessID", 0))
            parent = int(data.get("ParentProcessID", 0))
            if event == 2:
                self.pids.pop(pid, None)
            elif parent in self.pids:
                self.pids[pid] = (parent, os.path.basename(str(data.get("ImageName", "child"))))
            return
        pid = data["EventHeader"]["ProcessId"]
        if pid not in self.pids:
            return
        key = (pid, data.get("FileObject"))
        if event == 14:
            self.objects.pop(key, None)
            return
        path = data.get("FileName") or data.get("FilePath") or self.objects.get(key)
        if not isinstance(path, str):
            return
        for prefix, drive in self.volumes.items():
            if path.startswith(prefix + "\\"):
                path = drive + path[len(prefix):]
                break
        if not Path(path).drive:
            return
        if event in (12, 30):
            self.objects[key] = path
            if len(self.objects) > 65536:
                self.objects.popitem(last=False)
        action = {12: "open", 15: "read", 16: "write", 18: "delete", 26: "delete",
                  27: "rename", 30: "write"}.get(event)
        if action:
            parent, label = self.pids[pid]
            self.emit([time.time(), pid, parent, label, action, path])

    def close(self):
        self.trace.stop()
