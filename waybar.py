import argparse
import json
import signal
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta

from tracker import WEEKLY_TARGET, Tracker, clock_time, database_path, hours_minutes, week_totals


def status(path, now):
    today = datetime.fromtimestamp(now).date()
    weekday = today.weekday()
    monday = today - timedelta(days=weekday)
    if path.exists():
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=0.25)) as connection:
            totals, running = week_totals(connection, monday, now)
        today_seconds, week_seconds = totals[weekday], sum(totals)
    else:
        today_seconds, week_seconds, running = 0, 0, False

    state = "Tracking" if running else "Paused" if today_seconds else "Ready"
    goal = WEEKLY_TARGET // 3600
    return {
        "text": clock_time(today_seconds),
        "class": state.lower(),
        "tooltip": (
            f"WorkTracker · {state}\n"
            f"Today  {hours_minutes(today_seconds)}\n"
            f"This week  {hours_minutes(week_seconds)} / {goal}h\n"
            "Left-click to open WorkTracker\n"
            "Right-click to start or pause"
        ),
    }


def main():
    parser = argparse.ArgumentParser(description="Show or control WorkTracker from Waybar.")
    parser.add_argument("--toggle", action="store_true", help="start or pause tracking")
    if parser.parse_args().toggle:
        with closing(Tracker()) as tracker:
            tracker.toggle()
        return

    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    path = database_path().absolute()
    while True:
        try:
            current = status(path, int(time.time()))
        except (OSError, sqlite3.Error):
            current = {
                "text": "–",
                "class": "unavailable",
                "tooltip": "Could not read tracked time\nClick to open WorkTracker",
            }
        print(json.dumps(current), flush=True)
        time.sleep(1 - time.time() % 1)


if __name__ == "__main__":
    main()
