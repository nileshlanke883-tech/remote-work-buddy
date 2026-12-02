"""Slack remote-work companion. Run with: python app.py"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("remote-work-buddy")

DB_PATH = Path(os.getenv("DATABASE_PATH", "remote_work_buddy.db"))
WORK_MINUTES = int(os.getenv("DEFAULT_WORK_MINUTES", "50"))
BREAK_MINUTES = int(os.getenv("DEFAULT_BREAK_MINUTES", "10"))
POLL_SECONDS = max(10, int(os.getenv("REMINDER_POLL_SECONDS", "30")))
TZ = ZoneInfo(os.getenv("TIMEZONE", "Asia/Kolkata"))


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init_db() -> None:
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, channel_id TEXT NOT NULL,
                started_at TEXT NOT NULL, ended_at TEXT, work_minutes INTEGER NOT NULL,
                break_minutes INTEGER NOT NULL, next_break_at TEXT NOT NULL,
                break_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS sessions_active ON sessions(ended_at, user_id);
        """)


def now() -> datetime:
    return datetime.now(TZ)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def active_session(user_id: str):
    with connect() as db:
        return db.execute("SELECT * FROM sessions WHERE user_id=? AND ended_at IS NULL ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()


def start_session(user_id: str, channel_id: str, work: int, pause: int):
    started = now()
    with connect() as db:
        cur = db.execute("INSERT INTO sessions(user_id,channel_id,started_at,work_minutes,break_minutes,next_break_at) VALUES(?,?,?,?,?,?)",
                         (user_id, channel_id, iso(started), work, pause, iso(started + timedelta(minutes=work))))
        return cur.lastrowid


def stop_session(user_id: str):
    with connect() as db:
        row = db.execute("SELECT * FROM sessions WHERE user_id=? AND ended_at IS NULL ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
        if row:
            db.execute("UPDATE sessions SET ended_at=? WHERE id=?", (iso(now()), row["id"]))
        return row


def duration_minutes(started: str, ended: str | None = None) -> int:
    start = datetime.fromisoformat(started)
    finish = datetime.fromisoformat(ended) if ended else now()
    return max(0, int((finish - start).total_seconds() // 60))


app = App(token=os.environ.get("SLACK_BOT_TOKEN"))


@app.command("/buddy")
def buddy(ack, command, respond, client):
    ack()
    user_id, channel_id = command["user_id"], command["channel_id"]
    parts = command.get("text", "").strip().split()
    action = parts[0].lower() if parts else "help"

    if action == "start":
        current = active_session(user_id)
        if current:
            respond(f"You already have a work session running. Next break is <t:{int(datetime.fromisoformat(current['next_break_at']).timestamp())}:R>.")
            return
        try:
            work = int(parts[1]) if len(parts) > 1 else WORK_MINUTES
            pause = int(parts[2]) if len(parts) > 2 else BREAK_MINUTES
            if not (1 <= work <= 240 and 1 <= pause <= 60):
                raise ValueError
        except ValueError:
            respond("Usage: `/buddy start [work minutes 1-240] [break minutes 1-60]`")
            return
        start_session(user_id, channel_id, work, pause)
        respond(f"Work session started: {work} minutes of focus, then a {pause}-minute break. I’ll remind you here.")
    elif action == "stop":
        row = stop_session(user_id)
        respond("Session stopped after %d minutes with %d break reminders." % (duration_minutes(row["started_at"], iso(now())), row["break_count"]) if row else "You don’t have an active session.")
    elif action == "status":
        row = active_session(user_id)
        if not row:
            respond("No active session. Start one with `/buddy start`.")
        else:
            next_break = datetime.fromisoformat(row["next_break_at"]).astimezone(TZ).strftime("%I:%M %p")
            respond(f"Working for {duration_minutes(row['started_at'])} minutes. Next break at {next_break} ({TZ.key}). Breaks reminded: {row['break_count']}.")
    elif action == "report":
        today = now().date().isoformat()
        with connect() as db:
            rows = db.execute("SELECT * FROM sessions WHERE user_id=? AND started_at >= ? ORDER BY started_at", (user_id, today)).fetchall()
        minutes = sum(duration_minutes(r["started_at"], r["ended_at"]) for r in rows)
        breaks = sum(r["break_count"] for r in rows)
        respond(f"Today: {minutes // 60}h {minutes % 60}m tracked across {len(rows)} session(s), with {breaks} break reminder(s).")
    else:
        respond("Commands: `/buddy start [work-minutes] [break-minutes]`, `/buddy stop`, `/buddy status`, `/buddy report`.")


def reminder_loop(client) -> None:
    while True:
        try:
            current = now()
            with connect() as db:
                due = db.execute("SELECT * FROM sessions WHERE ended_at IS NULL AND next_break_at <= ?", (iso(current),)).fetchall()
                for row in due:
                    client.chat_postMessage(channel=row["channel_id"], text=f"<@{row['user_id']}> Time for a {row['break_minutes']}-minute break. Step away, stretch, and come back refreshed.")
                    db.execute("UPDATE sessions SET break_count=break_count+1,next_break_at=? WHERE id=? AND ended_at IS NULL",
                               (iso(current + timedelta(minutes=row["break_minutes"])), row["id"]))
        except Exception:
            log.exception("Reminder loop failed; will retry")
        time.sleep(POLL_SECONDS)


def main() -> None:
    missing = [key for key in ("SLACK_BOT_TOKEN", "SLACK_APP_TOKEN") if not os.getenv(key)]
    if missing:
        raise SystemExit("Missing configuration: " + ", ".join(missing) + ". Copy .env.example to .env and fill in the Slack tokens.")
    init_db()
    threading.Thread(target=reminder_loop, args=(app.client,), daemon=True).start()
    log.info("Remote Work Buddy is running")
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()


if __name__ == "__main__":
    main()
