"""Local task: build a Markdown heading index, measuring each read."""
import json
import statistics
import time
from pathlib import Path



latencies = []
headings = []
for doc in sorted(Path("docs").glob("*.md")):
    start = time.perf_counter_ns()
    text = doc.read_text(encoding="utf8")
    latencies.append((time.perf_counter_ns() - start)/1000)
    headings.extend(line for line in text.splitlines() if line.startswith("# "))
Path("INDEX.md").write_text("\n".join(headings), encoding="utf8")

print(json.dumps({"read_us":statistics.median(latencies),
                  "p95_us":statistics.quantiles(latencies,n=20)[18]}))
