"""Paired process-tree measurements for a deterministic local indexing task."""
import json
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

N = 500


def measure(root, watched):
    command = [sys.executable, "index_task.py"]
    if watched:
        command = [sys.executable, "-m", "agent_watchdog", "run", "--", *command]
    start = time.perf_counter()
    with subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE, text=True) as child:
        parent = psutil.Process(child.pid)
        peak = 0
        cpu = {}
        while child.poll() is None:
            try:
                rss = 0
                for p in [parent, *parent.children(recursive=True)]:
                    try:
                        times = p.cpu_times()
                        cpu[p.pid] = times.user + times.system
                        rss += p.memory_info().rss
                    except psutil.Error:
                        pass
                peak = max(peak, rss)
            except psutil.Error:
                pass
            time.sleep(.005)
        lines = child.stdout.read().splitlines()
    elapsed = (time.perf_counter()-start)*1000
    if child.returncode:
        raise RuntimeError(lines)
    data = next(json.loads(line) for line in lines if line.startswith("{"))
    assert len((root / "INDEX.md").read_text().splitlines()) == N
    return {"elapsed_ms":elapsed, "peak_rss_MiB":peak/1048576, "cpu_ms":1000*sum(cpu.values()),
            "median_read_us":data["read_us"], "p95_read_us":data["p95_us"]}


def main():
    import os
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        root = base / "project"
        (root / "docs").mkdir(parents=True)
        os.environ["WATCHDOG_HOME"] = str(base / "store")
        shutil.copyfile(Path(__file__).with_name("index_task.py"), root / "index_task.py")
        for i in range(N):
            (root/"docs"/f"{i}.md").write_text(f"# Topic {i}\n" + "Example paragraph.\n"*100)
        runs = {"baseline":[], "portable":[]}
        for n in range(8):
            for mode in (list(runs) if n%2 else reversed(runs)):
                row = measure(root, mode=="portable")
                if n:
                    runs[mode].append(row)
        output = {"os":platform.system()+" "+platform.release(), "python":platform.python_version(),
                  "files":N, "pairs":7}
        for mode, rows in runs.items():
            output[mode] = {k:round(statistics.median(r[k] for r in rows),2) for k in rows[0]}
        print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
