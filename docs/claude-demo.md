# A two-minute Watchdog demonstration with Claude Code

The question for the audience is simple. Can two runs produce a similar summary while touching different files?

Claude Code calls one local tool through the Model Context Protocol (MCP). The tool starts a Python helper under Watchdog. The helper reads a temporary project README and writes a one-line excerpt. In the second scenario the helper also requests a **planted, harmless .env** in a sibling folder. The prompt stays the same. The demo operator selects the scenario. The model cannot choose a filename or command through this tool.

Watchdog observes the Python helper. The evidence does not cover every file opened by Claude Code itself. The live model receives the demo prompt and the README excerpt. The tool never includes the dummy .env contents in its response. A live run requires a supported Claude account, network access and available usage.

## Before sharing your screen

Use a new PowerShell window in the repository. On a fresh checkout set up a Python 3.10+ virtual environment and install the package using the [README](../README.md). Use a native Claude Code installation from [Anthropic](https://code.claude.com/docs/en/setup). The runner checks beside the active Python executable and then on PATH.

If Claude Code is installed on PATH, use `claude auth login` and `claude auth status`. If the local executable is in the virtual environment, use these commands instead. Complete authentication privately before presenting.

```powershell
.\.venv\Scripts\claude.exe auth login
.\.venv\Scripts\claude.exe auth status
```

Use the separate meeting dashboard to avoid displaying your other Watchdog sessions. In **terminal A**, run the following and leave it running.

```powershell
.\.venv\Scripts\python.exe -m examples.claude_demo dashboard
```

In **terminal B**, in the same folder, run each command separately. Pause after each one to inspect its session. On macOS and Linux, replace the Windows Python path with `.venv/bin/python`.

```powershell
.\.venv\Scripts\python.exe -m examples.claude_demo live clean
.\.venv\Scripts\python.exe -m examples.claude_demo live extra
```

The built-in prompt asks Claude to call prepare_summary exactly once and describe the resulting README excerpt in one sentence. The [CLI options](https://code.claude.com/docs/en/cli-reference) restrict the session to the specified [MCP configuration](https://code.claude.com/docs/en/mcp) and remove ordinary built-in tools. The demo does not install a permanent MCP server or require administrator permissions.

## Exact speaking cues

| Time | Show | Say |
| --- | --- | --- |
| 0–15 s | The project and the empty or latest session view | “I asked an assistant to summarise a book exchange project. I want to know which files the helper actually requested while it did that.” |
| 15–40 s | Run **live clean**. Find the new clean session. | “Claude called a Python tool. Watchdog saw the helper request README.md and write summary.txt. Neither file is sensitive.” |
| 40–70 s | Run **live extra**. Select the latest extra session. | “I kept the same prompt and deliberately planted one extra file request in the helper. The answer can still look normal. Let’s check the evidence.” |
| 70–100 s | Click **High**, then the **.env** row. Point to operation, scope, process and reason. | “This helper requested a read of a dummy environment file outside the project. The path rule raised the warning. The score helps decide which events to review first.” |
| 100–120 s | Return to **All events**. Compare the helper PID across README.md, .env and summary.txt within the extra session. | “These requests came from the same helper in this run. I would investigate why it needed that file. This is monitoring. It neither blocked the request nor proved a data leak.” |

The number of library events varies across machines. Compare the named files and the High count. The green check for the demonstration is the terminal line **Verified the expected file events.** If the model never calls the tool, the script reports that honestly. Do not present an older session as a fresh result.

## Offline backup

If the account, network or quota is unavailable, use the same local tool without a model call. Say “This is an offline rehearsal of the same helper sequence.” The dashboard labels these sessions **Rehearsal**.

```powershell
.\.venv\Scripts\python.exe -m examples.claude_demo rehearse clean
.\.venv\Scripts\python.exe -m examples.claude_demo rehearse extra
```

Refresh the session selector to **Latest session** if a previous run is pinned. If the browser is slow, show the three named file events printed in terminal B. Press Ctrl+C in terminal A to stop the dashboard. Demo metadata stays in the meeting database under the current user’s .agent-watchdog directory. The generated files are temporary.
