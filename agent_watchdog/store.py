"""Append-only local records. An ending is a separate row so crashes stay visible."""
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
 id TEXT PRIMARY KEY, started REAL, label TEXT, root TEXT, collector TEXT, pid INTEGER);
CREATE TABLE IF NOT EXISTS endings(
 session TEXT PRIMARY KEY, finished REAL, exit_code INTEGER);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, session TEXT, ts REAL, pid INTEGER, ppid INTEGER,
 process TEXT, op TEXT, path TEXT, scope TEXT, level TEXT, reason TEXT, score INTEGER);
CREATE INDEX IF NOT EXISTS by_session ON events(session,id);
"""


class Store:
    def __init__(self, home=None):
        home = Path(home or os.getenv("WATCHDOG_HOME", Path.home() / ".agent-watchdog"))
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = home / "sessions.sqlite3"
        self.db = sqlite3.connect(path, timeout=10)
        if os.name == "posix":
            path.chmod(0o600)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if 'supervisor' not in {r[1] for r in self.db.execute('PRAGMA table_info(events)')}:
            self.db.execute('ALTER TABLE events ADD COLUMN supervisor INTEGER DEFAULT 0')

    def start(self, label, policy, collector, pid):
        self.sid = uuid.uuid4().hex[:12]
        with self.db:
            self.db.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?)",
                            (self.sid, time.time(), label, str(policy.root), collector, pid))
        return self.sid

    def append(self, rows):
        with self.db:
            self.db.executemany("""INSERT INTO events(session,ts,pid,ppid,process,op,path,scope,level,reason,score,supervisor)
            VALUES(:session,:ts,:pid,:ppid,:process,:op,:path,:scope,:level,:reason,:score,:supervisor)""", rows)

    def finish(self, code):
        with self.db:
            self.db.execute("INSERT INTO endings VALUES(?,?,?)", (self.sid, time.time(), code))

    def sessions(self):
        return [dict(r) for r in self.db.execute("""SELECT s.*,x.finished,x.exit_code,
        count(e.id) AS total, count(CASE WHEN e.level='high' THEN 1 END) AS high,
        count(CASE WHEN e.level='review' THEN 1 END) AS review
        FROM sessions s LEFT JOIN endings x ON x.session=s.id LEFT JOIN events e ON e.session=s.id
        GROUP BY s.id ORDER BY s.started DESC""")]

    def session(self, key="latest"):
        for s in self.sessions():
            if key in ("latest", s["id"]):
                return s
        raise ValueError("No matching session. Run watchdog demo first.")

    def events(self, sid):
        return (dict(r) for r in self.db.execute("SELECT * FROM events WHERE session=? ORDER BY ts,id", (sid,)))

    def export(self, s, stream):
        for e in self.events(s["id"]):
            print(json.dumps({"schema": 1, "agent": s["label"], "collector": s["collector"], **e}), file=stream)

    def close(self):
        self.db.close()
