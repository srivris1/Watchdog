# Security policy

The main branch is the current alpha. Send security concerns through [GitHub private vulnerability reporting](https://github.com/srivris1/Watchdog/security/advisories/new) when available. If it is unavailable, open an issue requesting a private contact method without including the vulnerability details. Never attach a real database, access token, customer filename, browser URL token or credential.

## Local trust boundary

- Run only commands you trust and have permission to observe. Use a separate account or sandbox when evaluating untrusted software. Watchdog does not isolate or block the monitored command.
- Portable mode adds a Python startup hook and a Node preload to the launched environment. A child can ignore or alter these hooks or the temporary metadata. Their presence can change startup behavior. Existing sitecustomize modules may be shadowed.
- The local database is append-only by application convention. It is neither encrypted nor tamper-proof. Restrict the data folder to your account. Paths, labels, exports and local browser history can identify people and projects.
- The dashboard is opt-in, binds to IPv4 loopback, validates the Host header and uses a fresh random path. Anyone with access to that local URL can read the data. Keep the terminal and link private. Close the server after use.
- Native Windows and macOS sources may receive machine-wide events before process filtering. Only selected file metadata goes to the database. Prefer the least privileged mode that meets your needs. Never elevate an untrusted agent to enable tracing.
- Monitor just the selected task. The daemon is foreground-only and matches explicit names for the current user and specified root. Review local consent and workplace requirements first.
- Dependencies need network access for first installation unless pre-staged. The monitor has no telemetry or outbound API client. The wrapped program and your browser can use the network independently.
