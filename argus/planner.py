"""What the user has to do on a day: calendar events, to-dos, and deadlines found in email.

The macOS Calendar database is opened read-only. Its ``OccurrenceCache`` already expands recurring
and multi-day events into one row per event and day (``day`` is local midnight, in seconds since
2001-01-01 UTC), so no recurrence rules are evaluated here.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from argus.config import Config
from argus.fitness.nutrition import is_training_day

log = logging.getLogger(__name__)

CALENDAR_DB = Path.home() / "Library/Group Containers/group.com.apple.calendar/Calendar.sqlitedb"
APPLE_EPOCH = 978307200  # 2001-01-01 UTC as a unix timestamp
LOOKAHEAD_DAYS = 3  # deadlines and to-dos this many days ahead are listed as "coming up"
MAIL_WINDOW = timedelta(days=90)  # how far back an email with a deadline may have arrived
TITLE_CHARS = 200

_EVENTS_SQL = (
    "SELECT i.summary, i.all_day, coalesce(o.occurrence_start_date, o.occurrence_date), "
    "o.occurrence_end_date, l.title "
    "FROM OccurrenceCache o JOIN CalendarItem i ON i.ROWID = o.event_id "
    "LEFT JOIN Location l ON l.ROWID = i.location_id "
    "WHERE o.day = ? AND o.next_reminder_date IS NULL "
    "AND coalesce(i.hidden, 0) = 0 AND coalesce(i.status, 0) != 3 "  # 3: cancelled
    "ORDER BY i.all_day DESC, 3"
)


@dataclass(frozen=True)
class Event:
    title: str
    start: datetime | None  # local naive; None for all-day events
    end: datetime | None
    location: str = ""


def _clean(text: object) -> str:
    return " ".join(str(text or "").split())[:TITLE_CHARS]


def read_events(db_path: Path, day: date) -> list[Event]:
    """The day's events, all-day ones first. Raises ``sqlite3.Error`` if the calendar is unreadable."""
    midnight = datetime(day.year, day.month, day.day).timestamp() - APPLE_EPOCH
    with closing(sqlite3.connect(f"{Path(db_path).absolute().as_uri()}?mode=ro", uri=True)) as c:
        rows = c.execute(_EVENTS_SQL, (midnight,)).fetchall()
    out: list[Event] = []
    for title, all_day, start, end, location in rows:
        times = (None, None) if all_day else tuple(
            datetime.fromtimestamp(t + APPLE_EPOCH) if t is not None else None for t in (start, end))
        event = Event(_clean(title) or "(untitled)", *times, _clean(location))
        if event not in out:  # the same holiday often comes from two subscribed calendars
            out.append(event)
    return out


def parse_deadline(text: str | None) -> tuple[date, str] | None:
    """(date, "HH:MM" or "") of a triage deadline; None if it is not an ISO date/datetime."""
    try:
        d = datetime.fromisoformat((text or "").strip())
    except ValueError:
        return None
    if d.tzinfo is not None:
        d = d.astimezone().replace(tzinfo=None)
    return d.date(), f"{d:%H:%M}" if len(text.strip()) > 10 else ""


class Planner:
    def __init__(self, cfg: Config, store, calendar_db: Path = CALENDAR_DB) -> None:
        self._cfg = cfg
        self._store = store
        self._calendar_db = calendar_db

    def text(self, day: date) -> str:
        """Plain-text facts for ``day``. Event titles and email lines are untrusted text."""
        until = day + timedelta(days=LOOKAHEAD_DAYS)
        parts = [f"Date: {day:%Y-%m-%d %A}", self._calendar(day)]
        todos = self._store.open_todos()
        mails = self._mail_deadlines(day, until)

        def due(t: dict) -> date | None:
            return date.fromisoformat(t["due"]) if t["due"] else None

        def section(head: str, lines: list[str]) -> None:
            parts.append(head + ("\n" + "\n".join(lines) if lines else " none"))

        section("Overdue to-dos:", [_todo(t) for t in todos if due(t) and due(t) < day])
        section("Due this day:", [_todo(t) for t in todos if due(t) == day]
                + [_mail(m) for m in mails if m["date"] == day])
        section(f"Coming up in the next {LOOKAHEAD_DAYS} days:",
                [_todo(t) for t in todos if due(t) and day < due(t) <= until]
                + [_mail(m) for m in mails if m["date"] > day])
        section("To-dos without a date:", [_todo(t) for t in todos if not due(t)])
        later = sum(1 for t in todos if due(t) and due(t) > until)
        if later:
            parts.append(f"Later to-dos not shown: {later}")
        if self._cfg.fitness.enabled:
            workouts = self._store.workouts_between(day, day)
            training = is_training_day(day, workouts, self._cfg.fitness)
            parts.append("Training day" if training else "Rest day (no training)")
        return "\n".join(parts)

    def _calendar(self, day: date) -> str:
        try:
            events = read_events(self._calendar_db, day)
        except (sqlite3.Error, OSError) as e:
            log.warning("cannot read the calendar: %s", e)
            return "Calendar: could not be read"
        if not events:
            return "Calendar: no events"
        lines = []
        for e in events:
            when = "all day" if e.start is None else f"{e.start:%H:%M}" + (f"-{e.end:%H:%M}" if e.end else "")
            lines.append(f"- {when} {e.title}" + (f" @ {e.location}" if e.location else ""))
        return "Calendar:\n" + "\n".join(lines)

    def _mail_deadlines(self, day: date, until: date) -> list[dict]:
        closed = self._store.closed_mail_ids()
        start = datetime(day.year, day.month, day.day)
        out = []
        for r in self._store.triage_between(start - MAIL_WINDOW, start + timedelta(days=1),
                                            important_only=True):
            parsed = parse_deadline(r["deadline"])
            if parsed and day <= parsed[0] <= until and r["mail_id"] not in closed:
                out.append({**r, "date": parsed[0], "time": parsed[1]})
        return sorted(out, key=lambda r: (r["date"], r["time"] or "99"))


def _todo(t: dict) -> str:
    when = " ".join(x for x in (t["due"], t["due_time"]) if x)
    return f"- to-do #{t['id']}: {t['text']}" + (f" (due {when})" if when else "")


def _mail(m: dict) -> str:
    what = _clean(m["action"] or m["summary"] or m["subject"])
    when = f"{m['date']} {m['time']}".strip()
    return f"- email mail_id={m['mail_id']}: {what} (deadline {when}; from {_clean(m['sender'])})"
