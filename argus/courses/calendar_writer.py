"""Add, replace and remove events in Argus's own "myCourses" calendar through the Calendar app.

Only events whose uid Argus stored are ever deleted, and only inside that one calendar.
"""

from __future__ import annotations

import subprocess
from datetime import datetime, timedelta

CALENDAR = "myCourses"
TIMEOUT = 150  # the first call waits for the user to allow controlling Calendar

_DATE = '''on mk(y, m, d, s)
  set t to current date
  set day of t to 1
  set year of t to (y as integer)
  set month of t to (m as integer)
  set day of t to (d as integer)
  set time of t to (s as integer)
  return t
end mk
'''
_DELETE = '''    if oldUid is not "" then
      if (count of (every event of c whose uid is oldUid)) > 0 then delete (every event of c whose uid is oldUid)
    end if
'''
PUT_SCRIPT = _DATE + '''on run argv
  set {calName, oldUid, ttl, loc, notes, isAllDay} to items 1 thru 6 of argv
  set a to my mk(item 7 of argv, item 8 of argv, item 9 of argv, item 10 of argv)
  set b to my mk(item 11 of argv, item 12 of argv, item 13 of argv, item 14 of argv)
  tell application "Calendar"
    if not (exists calendar calName) then make new calendar with properties {name:calName}
    set c to first calendar whose name is calName
    set n to make new event at end of events of c with properties {summary:ttl, start date:a, end date:b, allday event:(isAllDay is "1"), location:loc, description:notes}
    set newUid to uid of n
''' + _DELETE + '''    return newUid
  end tell
end run'''
REMOVE_SCRIPT = '''on run argv
  set {calName, oldUid} to items 1 thru 2 of argv
  tell application "Calendar"
    if not (exists calendar calName) then return
    set c to first calendar whose name is calName
''' + _DELETE + '''  end tell
end run'''


class CalendarError(Exception):
    pass


def _run(script: str, args: list[str]) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script, *args], capture_output=True, text=True, timeout=TIMEOUT)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise CalendarError(f"{type(e).__name__}") from e
    if r.returncode != 0:
        raise CalendarError((r.stderr or "").strip()[:300] or f"osascript exited {r.returncode}")
    return r.stdout.strip()


def _parts(d: datetime) -> list[str]:
    return [str(d.year), str(d.month), str(d.day), str(d.hour * 3600 + d.minute * 60)]


def put_event(title: str, start: datetime, end: datetime | None, all_day: bool, location: str,
              notes: str, old_uid: str | None = None) -> str:
    """Create the event (then remove ``old_uid``, its previous version); returns the new uid."""
    if all_day:
        start = datetime(start.year, start.month, start.day)
        end = start + timedelta(days=1)
    elif end is None or end <= start:
        end = start + timedelta(minutes=1)
    uid = _run(PUT_SCRIPT, [CALENDAR, old_uid or "", title, location, notes, "1" if all_day else "0",
                            *_parts(start), *_parts(end)])
    if not uid:
        raise CalendarError("Calendar returned no event id")
    return uid


def remove_event(uid: str) -> None:
    _run(REMOVE_SCRIPT, [CALENDAR, uid])
