"""Saved history: every interview, its inputs, transcript and report, in a local SQLite file (data/app.db).

The live interview state itself is saved by LangGraph's SQLite checkpointer (data/checkpoints.db);
this table is the index of interviews for the History screen, plus the final report.
"""
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "app.db"
_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init() -> None:
    with _lock, _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS interviews (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                mode TEXT NOT NULL,
                job_title TEXT,
                company TEXT,
                status TEXT NOT NULL,          -- in_progress | scoring | done | failed
                profile_json TEXT,
                job_json TEXT,
                turns_json TEXT,
                result_json TEXT,              -- {"score", "scores", "report"}
                score INTEGER
            );
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                data_json TEXT NOT NULL
            );
            """
        )
        cols = {r["name"] for r in c.execute("PRAGMA table_info(interviews)")}
        if "preset" not in cols:  # added with custom presets
            c.execute("ALTER TABLE interviews ADD COLUMN preset TEXT")
        if "settings_json" not in cols:
            c.execute("ALTER TABLE interviews ADD COLUMN settings_json TEXT")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_profile(profile: dict) -> None:
    with _lock, _conn() as c:
        c.execute("INSERT INTO profiles (created_at, data_json) VALUES (?, ?)", (now(), json.dumps(profile)))


def latest_profile() -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT data_json FROM profiles ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row["data_json"]) if row else None


def latest_profile_time() -> str | None:
    with _conn() as c:
        row = c.execute("SELECT created_at FROM profiles ORDER BY id DESC LIMIT 1").fetchone()
    return row["created_at"] if row else None


def finished() -> list[dict]:
    """Scored interviews, oldest first, for the dashboard."""
    with _conn() as c:
        rows = c.execute(
            "SELECT id, created_at, mode, job_title, company, score, result_json FROM interviews "
            "WHERE status = 'done' ORDER BY created_at"
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["result"] = json.loads(d.pop("result_json") or "{}")
        out.append(d)
    return out


def create_interview(iid: str, mode: str, profile: dict, job: dict, settings: dict | None = None) -> None:
    settings = settings or {}
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO interviews (id, created_at, mode, job_title, company, status, profile_json, job_json, turns_json, "
            "preset, settings_json) VALUES (?, ?, ?, ?, ?, 'in_progress', ?, ?, '[]', ?, ?)",
            (iid, now(), mode, job.get("title", ""), job.get("company", ""), json.dumps(profile), json.dumps(job),
             settings.get("label", ""), json.dumps(settings)),
        )


def update(iid: str, **fields) -> None:
    sets, values = [], []
    for k, v in fields.items():
        sets.append(f"{k} = ?")
        values.append(json.dumps(v) if k.endswith("_json") else v)
    with _lock, _conn() as c:
        c.execute(f"UPDATE interviews SET {', '.join(sets)} WHERE id = ?", (*values, iid))


def get(iid: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM interviews WHERE id = ?", (iid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    for k in ("profile_json", "job_json", "turns_json", "result_json", "settings_json"):
        d[k.removesuffix("_json")] = json.loads(d.pop(k)) if d.get(k) else None
    return d


def list_all() -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT id, created_at, mode, preset, job_title, company, status, score, turns_json FROM interviews ORDER BY created_at DESC"
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["questions"] = len(json.loads(d.pop("turns_json") or "[]"))
        out.append(d)
    return out


def delete(iid: str) -> None:
    with _lock, _conn() as c:
        c.execute("DELETE FROM interviews WHERE id = ?", (iid,))
