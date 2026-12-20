# JSON Lines v1

Each line is a UTF-8 JSON object for one recorded event. A session with no events exports zero lines. Multiple events can describe one action, including nested Node filesystem calls or repeated Python opens. Count events separately from unique paths.

| Field | Meaning |
| --- | --- |
| schema | Integer version, currently 1 |
| session, id | Random session identifier and database row number |
| agent, collector | User label or executable basename and portable, strace, etw or fs_usage |
| ts | Unix timestamp in seconds, possibly fractional. Some native adapters use receipt time. |
| pid, ppid | Origin process ID and immediate parent ID when available. Zero means unknown. |
| supervisor | Nearest inherited Python or Node runtime ID, zero when unavailable |
| process | Runtime or process label. Linux strace uses the generic label traced. |
| op | read, write, rename, delete or open. Portable mode describes a request. A write-capable open is classified as write. |
| path | Resolved absolute path, sensitive metadata even without file contents |
| scope | project, allowed or outside |
| level | info, review or high |
| reason | Human-readable rule result |
| score | Integer 0–100 for sorting. A high score alone never raises severity. |

Events are sorted by timestamp then row ID. The SQLite file also holds sessions and endings. A session row contains the launcher PID, which may be an intermediate launcher or strace. A missing ending means open or interrupted. The dashboard and CLI display event times in local time.
