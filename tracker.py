import os
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from time import time as current_timestamp


WEEKLY_TARGET = 40 * 60 * 60
WEEKDAYS = 0b0011111


@dataclass(frozen=True)
class Session:
    id: int
    started_at: int
    ended_at: int | None


@dataclass(frozen=True)
class Summary:
    today: date
    monday: date
    daily_seconds: tuple[int, ...]
    running: bool
    plan: int

    @property
    def today_seconds(self):
        return self.daily_seconds[self.today.weekday()]

    @property
    def week_seconds(self):
        return sum(self.daily_seconds)

    @property
    def planned_days_left(self):
        return (self.plan >> self.today.weekday()).bit_count()


def local_midnight(day):
    return int(datetime.combine(day, time.min).timestamp())


def database_path():
    data_home = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(data_home) / "worktracker" / "sessions.sqlite3"


def clock_time(seconds):
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def hours_minutes(seconds):
    hours, remainder = divmod(seconds, 3600)
    return f"{hours}h {remainder // 60:02}m"


def week_totals(connection, monday, now):
    boundaries = [local_midnight(monday + timedelta(days=day)) for day in range(8)]
    sessions = connection.execute(
        """SELECT started_at, ended_at FROM sessions
           WHERE ended_at IS NULL OR (ended_at > ? AND started_at < ?)""",
        (boundaries[0], now),
    )
    totals = [0] * 7
    running = False
    for start, end in sessions:
        if end is None:
            running = True
            end = now
        for day, (left, right) in enumerate(zip(boundaries, boundaries[1:])):
            totals[day] += max(0, min(end, right, now) - max(start, left))
    return tuple(totals), running


class Tracker:
    def __init__(self, path=None):
        if path is None:
            path = database_path()

        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                started_at INTEGER NOT NULL,
                ended_at INTEGER CHECK (ended_at >= started_at)
            );
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_session
            ON sessions ((1)) WHERE ended_at IS NULL;
            CREATE TABLE IF NOT EXISTS week_plans (
                monday TEXT PRIMARY KEY,
                days INTEGER NOT NULL CHECK (days BETWEEN 0 AND 127)
            );
        """)

    def close(self):
        self.connection.close()

    def toggle(self, now=None):
        now = int(current_timestamp()) if now is None else now
        with self.connection:
            paused = self.connection.execute(
                "UPDATE sessions SET ended_at = max(started_at, ?) WHERE ended_at IS NULL",
                (now,),
            ).rowcount
            if not paused:
                self.connection.execute("INSERT INTO sessions (started_at) VALUES (?)", (now,))

    def sessions(self, monday):
        rows = self.connection.execute(
            """SELECT rowid, started_at, ended_at FROM sessions
               WHERE started_at < ?
                 AND (ended_at IS NULL OR (ended_at > ? AND ended_at > started_at))
               ORDER BY started_at DESC, rowid DESC""",
            (local_midnight(monday + timedelta(days=7)), local_midnight(monday)),
        )
        return [Session(*row) for row in rows]

    def active_session(self):
        row = self.connection.execute(
            "SELECT rowid, started_at, ended_at FROM sessions WHERE ended_at IS NULL"
        ).fetchone()
        return Session(*row) if row is not None else None

    def save_session(self, start, end, session=None, now=None):
        now = int(current_timestamp()) if now is None else now
        if start > now or (end is not None and end > now):
            raise ValueError("Choose a time in the past.")
        if end is None and (session is None or session.ended_at is not None):
            raise ValueError("Enter an end time for this session.")
        if end is not None and end <= start:
            raise ValueError("The end time must be after the start.")

        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            session_id = session.id if session is not None else 0
            overlaps = self.connection.execute(
                """SELECT 1 FROM sessions WHERE rowid != ?
                   AND (ended_at IS NULL OR (ended_at > ? AND ended_at > started_at))
                   AND (? IS NULL OR started_at < ?) LIMIT 1""",
                (session_id, start, end, end),
            ).fetchone()
            if overlaps:
                raise ValueError("This time overlaps another session.")
            if session is None:
                self.connection.execute(
                    "INSERT INTO sessions (started_at, ended_at) VALUES (?, ?)", (start, end)
                )
            else:
                updated = self.connection.execute(
                    """UPDATE sessions SET started_at = ?, ended_at = ?
                       WHERE rowid = ? AND started_at = ? AND ended_at IS ?""",
                    (start, end, session.id, session.started_at, session.ended_at),
                ).rowcount
                if not updated:
                    raise ValueError("This session changed. Reopen it to try again.")

    def skip_idle(self, session, idle_at, resumed_at):
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            row = self.connection.execute(
                "SELECT ended_at FROM sessions WHERE rowid = ? AND started_at = ?",
                (session.id, session.started_at),
            ).fetchone()
            if row is None or (row[0] is not None and row[0] < resumed_at):
                raise ValueError("This session changed. You can adjust it in Sessions.")

            end = row[0]
            self.connection.execute(
                "UPDATE sessions SET ended_at = ? WHERE rowid = ?",
                (max(session.started_at, idle_at), session.id),
            )
            if end is None or end > resumed_at:
                self.connection.execute(
                    "INSERT INTO sessions (started_at, ended_at) VALUES (?, ?)", (resumed_at, end)
                )

    def set_planned_day(self, monday, weekday, planned):
        bit = 1 << weekday
        with self.connection:
            self.connection.execute(
                """INSERT INTO week_plans VALUES (?, ?)
                   ON CONFLICT(monday) DO UPDATE SET days = (days & ~?) | ?""",
                (monday.isoformat(), (WEEKDAYS & ~bit) | (bit if planned else 0),
                 bit, bit if planned else 0),
            )

    def summary(self, now=None):
        now = int(current_timestamp()) if now is None else now
        today = datetime.fromtimestamp(now).date()
        monday = today - timedelta(days=today.weekday())
        totals, running = week_totals(self.connection, monday, now)
        plan = self.connection.execute(
            "SELECT days FROM week_plans WHERE monday = ?", (monday.isoformat(),)
        ).fetchone()
        return Summary(today, monday, totals, running, plan[0] if plan else WEEKDAYS)
