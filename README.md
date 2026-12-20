# Watchdog

[![Local monitor tests](https://github.com/srivris1/Watchdog/actions/workflows/test.yml/badge.svg)](https://github.com/srivris1/Watchdog/actions/workflows/test.yml)

Which files did a coding assistant ask to open while it was working on your README? Watchdog records supported file operations for a command and its helpers. Review the paths, times, process IDs and reasons for alerts on your own machine.

**Alpha.** Portable capture covers common Python and Node.js file requests, including attempts that fail. Linux can trace native commands with strace. Windows ETW and macOS fs_usage support are experimental. Watchdog cannot guarantee complete coverage, prevent access or prove a data leak.

![Thirty-second tour of the local session timeline, alert details and filters](docs/demo.gif)

## Run the demo

For a **Claude Code demonstration**, follow the [two-minute walkthrough](docs/claude-demo.md). It compares two runs of a monitored Python tool with the same prompt. The offline rehearsal works without a Claude account.

Use Python 3.10 or newer. Clone or unzip the repository first. On Windows double-click **Start-Watchdog.cmd**. On macOS or Linux run **sh start-watchdog.sh**. The launcher sets up a virtual environment, installs the package if needed, runs a harmless fixture and opens a local dashboard. The first installation needs package access. Stop the dashboard with Ctrl+C.

For a one-command CLI install with [pipx](https://pipx.pypa.io/), run this inside the checkout on any supported OS.

```sh
pipx install .
```

For development or testing, use a virtual environment. In Windows PowerShell, run the following from the repository folder. No activation or execution policy change is needed.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\watchdog.exe demo
.\.venv\Scripts\watchdog.exe report --alerts
.\.venv\Scripts\watchdog.exe dashboard --open
```

On macOS or Linux, use the following commands.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
watchdog demo
watchdog report --alerts
watchdog dashboard --open
```

The rest of the examples assume the virtual environment is active or the appropriate executable path is used. `python -m agent_watchdog` also works if the command name is taken.

### What to look for

1. The sample assistant reads README.md, writes summary.txt and later deletes draft.tmp in a temporary project.
2. A Python helper requests a planted `.env` and `notes.txt` from a sibling folder. Both contain harmless dummy text.
3. Select **High** and open the environment file event. Compare the helper ID with the writer of summary.txt. A Windows launcher can appear as the immediate parent, so a separate supervising runtime ID is shown when needed.
4. Select **Review** to find notes.txt. Runtime events are hidden initially. The total count includes them and varies between machines.
5. Use **Export JSONL** to save a local copy. File names can be private. Review and redact paths before sharing any export.

Browser notifications require permission and an open dashboard. The dashboard listens only on 127.0.0.1. Use the printed URL including its random path. Use `--port 0` if the default port 8765 is busy.

## Monitor a task

Launch a trusted Python or Node.js program using the wrapper. Set the root to the project you intend the agent to work in. The command runs in that directory. Everything after `--` belongs to your command.

```sh
watchdog run --label "Readme check" -- python -c "from pathlib import Path; Path('README.md').read_text(encoding='utf8')"
watchdog run --allow ../shared --rules examples/rules.yaml -- node -e "require('fs').readFileSync('README.md')"
watchdog sessions
watchdog report latest --alerts
watchdog export latest > session.jsonl
```

Use the dashboard download for UTF-8 output if your shell changes text encoding. To compare the demo with its expected files, run the following in the checkout.

```sh
watchdog demo
watchdog compare latest --declared examples/declared.txt
```

The input is one path per line, relative to the session root or absolute. The comparison uses sets of paths. It includes runtime libraries and repeated accesses collapse into a single path. An observed-only file deserves review. It may be a normal dependency.

### Coverage

| Collector | How to use it | What it observes and misses |
| --- | --- | --- |
| Portable, default | Normal CPython and Node startup | Inherited Python audit hooks and Node filesystem wrappers. Can miss isolated runtimes, custom native extensions, file descriptors, scripts that overwrite hooks, detached children and binaries. Calls may repeat or fail. |
| Linux native | Install strace, then use `watchdog run --collector native -- cat README.md` | Follows traced descendants and successful opens, unlinks and renames. Read/write describes open flags. Relative directory descriptors, unfinished lines and unusual filenames can limit attribution. No buffer dumps. |
| Windows native, experimental | Install `python -m pip install ".[windows]"` and use ETW in an authorised administrator console | Uses process and file providers. Correlates file objects and paths when available. Live privileged tracing is unverified. Never elevate an untrusted workload for monitoring. |
| macOS native, experimental | Authorise `sudo -v` first and use `--collector native` | Uses fs_usage and a sampled descendant list. Requires suitable permissions. Short tasks or unfamiliar trace formats can be missed. No Endpoint Security entitlement is assumed. |

An optional foreground watcher, `watchdog daemon --name my-agent --root .`, polls for an exact executable basename for your user under the selected directory and attaches to one run at a time. It requires native tracing permissions. Linux ptrace restrictions can deny attachment. Prefer the wrapper for short tasks. An empty timeline is a coverage warning.

### How decisions work

The [default YAML rules](agent_watchdog/rules.yaml) match sensitive names and path segments. A sensitive match takes priority over the allowlist. Other outside paths receive **Review** except for recognised runtime dependencies, which retain an outside scope with an informational label. Extra rule packs use the format in [examples/rules.yaml](examples/rules.yaml).

A logistic regression model ranks individual events using 11 binary features. The [training script](training/train.py) creates synthetic labels from explicit assumptions, then fits 12,800 examples. The test set contains 3,200 rows with different path templates. At a raw score threshold of 0.5, precision was 87.5%, recall 89.5%, and the false-alarm rate 8.5%. [Full confusion matrix and ROC AUC](training/metrics.json). This is a synthetic ranking exercise. The model does not predict malicious intent. Its score never overrides a path warning.

### Tests and measurements

From a checkout with the virtual environment active, run the following.

```sh
python -m unittest discover -s tests -v
python -m benchmarks.planted
python -m benchmarks.overhead
```

For training only, use a development installation in a fresh virtual environment so edited weights are loaded from the checkout.

```sh
python -m pip install -e ".[train]"
python -m training.train
python -m unittest discover -s tests -v
```

The [planted suite](benchmarks/planted.py) performs actual reads of 20 fake files. Windows 11 and Ubuntu under WSL both recorded all 20, flagged all 10 targets and flagged 0 of 10 controls. This small test checks known rules. The model evaluation above uses different data and a different decision.

The [Windows measurements](benchmarks/windows.json) compare a Python task indexing 500 Markdown files, with a warm-up and seven alternating pairs. The values are medians across runs. CPU time and summed resident memory are sampled across the process tree. Shared pages may be counted more than once. Sampling can miss peaks. Elapsed time includes startup.

| Windows 11, Python 3.13.7 | Baseline | Portable |
| --- | ---: | ---: |
| Wall time | 259.57 ms | 707.87 ms |
| CPU time | 203.12 ms | 515.62 ms |
| Peak resident memory | 19.41 MiB | 49.45 MiB |
| Median file read | 139.05 µs | 132.70 µs |
| 95th percentile file read | 194.04 µs | 239.97 µs |

The task took about 448 ms longer under monitoring. A small change in the median read is subject to caching and scheduling noise. This scripted workload is a baseline. Live agent overhead, privileged collection, signed releases and a three-week external trial remain open work.

### Local data and project material

The default database is `~/.agent-watchdog/sessions.sqlite3`. Set `WATCHDOG_HOME` to choose another private folder. After closing the monitor and dashboard you can archive or remove that database to clear the local history. The package stores labels, paths, processes and activity metadata. It omits file contents and command arguments. See the [event schema](docs/schema.md), [security notes](SECURITY.md), [contribution guide](CONTRIBUTING.md) and [MIT licence](LICENSE).

The [submission folder](submission/) contains the requirements, report and five-slide presentation. The design references were [Aegis](https://github.com/antropos17/Aegis), [AgentSight](https://github.com/eunomia-bpf/agentsight) and [Numbat](https://github.com/perplexityai/numbat). Watchdog implements its own local wrapper, file policy and review interface.
