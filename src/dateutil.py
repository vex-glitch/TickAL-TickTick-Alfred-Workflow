#!/usr/bin/env python3
"""
Shared date/time parsing and display helpers.
Single source of truth used by add_task.py, reschedule.py, and dispatch.py.
"""
import os as _os
import re
import time as _time
import calendar as _cal
from datetime import datetime, timezone as _tz

# ── Month tables ─────────────────────────────────────────────────────────────
MONTHS = ["january", "february", "march", "april", "may", "june",
          "july", "august", "september", "october", "november", "december"]

_MONTH_MAP = {}
for _i, _mn in enumerate(MONTHS, 1):
    _MONTH_MAP[_mn]      = _i
    _MONTH_MAP[_mn[:3]]  = _i   # jan, feb, mar …


# ── The day a task sits on ───────────────────────────────────────────────────
# ONE reading of a task's calendar day for every subsystem (the CRM's
# session entries since 2026-11-05; the meal plan had it first): the stamp
# converted into the task's OWN zone. TickTick writes an all-day task as
# midnight of its zone in UTC ("2026-09-26T22:00:00.000+0000" for a CEST
# 27 Sep), so the Mac's zone is only right when it is the task's zone -
# Vex's account writes Europe/London on API-made tasks while the Mac sits
# on Europe/Berlin. The Mac's zone is read by NAME (DST-aware for any
# date); a fixed offset taken from "now" is an hour off across a DST
# edge, which is a day off on a midnight stamp.

def local_zone():
    """The Mac's zone (via /etc/localtime), DST-aware for any date."""
    try:
        from zoneinfo import ZoneInfo
        name = _os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]
        return ZoneInfo(name)
    except Exception:
        return datetime.now().astimezone().tzinfo


def task_zone(task):
    """The zone a task's dates are READ in: its own timeZone field, else
    the Mac's."""
    name = ((task or {}).get("timeZone") or "").strip()
    if name:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except Exception:
            pass
    return local_zone()


def task_day(task):
    """The calendar day a task sits on - its startDate, else dueDate - as
    a date in the task's own zone; None when it carries no (readable)
    date."""
    raw = (task or {}).get("startDate") or (task or {}).get("dueDate")
    if not raw:
        return None
    try:
        txt = str(raw).replace("Z", "+00:00")
        if re.search(r"[+-]\d{4}$", txt):
            txt = txt[:-2] + ":" + txt[-2:]
        return datetime.fromisoformat(txt).astimezone(task_zone(task)).date()
    except (ValueError, TypeError, AttributeError):
        return None



def parse_time_span(text):
    """'11-7' → ((11, 0), (19, 0)): a tattoo day typed the way an artist
    says it (the backlog import's time question, Vex 2026-12-03). Hours
    with an optional :MM / .MM / h, am/pm words, any dash or 'to' between
    (en and em dashes too), spaces anywhere; an end before the start
    without an am/pm word reads as the afternoon (11-7 = 19:00, 9-5 =
    17:00, 12-8 = 20:00); 7-11 stays a morning; a lone time is a point
    (start = end). None when it does not read, or the end never comes
    after the start (13-1, 11-11)."""
    s = (text or "").strip().lower()
    if not s:
        return None
    s = re.sub(r"[\u2013\u2014\u2212]|\bto\b|\buntil\b|\btill\b", "-", s)
    s = re.sub(r"\s+", "", s)
    if s.count("-") > 1:
        return None
    parts = [p for p in s.split("-") if p]
    if not 1 <= len(parts) <= 2:
        return None

    def one(p):
        m = re.fullmatch(r"(\d{1,2})(?:[:.h](\d{2}))?h?(am|pm|a|p)?", p)
        if m:
            h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        else:
            m4 = re.fullmatch(r"(\d{2})(\d{2})", p)          # 1130
            if not m4:
                return None
            h, mi, ap = int(m4.group(1)), int(m4.group(2)), None
        if ap in ("pm", "p") and h < 12:
            h += 12
        if ap in ("am", "a") and h == 12:
            h = 0
        if not (0 <= h <= 23 and 0 <= mi <= 59):
            return None
        return h, mi, bool(ap)

    a = one(parts[0])
    if a is None:
        return None
    if len(parts) == 1:
        return (a[0], a[1]), (a[0], a[1])
    b = one(parts[1])
    if b is None:
        return None
    (sh, sm, _sap), (eh, em, eap) = a, b
    if not eap and (eh, em) < (sh, sm) and eh + 12 <= 23:
        eh += 12
    if (eh, em) <= (sh, sm):
        return None
    return (sh, sm), (eh, em)


# ── Normaliser ────────────────────────────────────────────────────────────────
def _bare_day_phrase(day, now=None):
    """'9' → '9 September' (this month), or the NEXT month once the day is
    past - today itself still counts as this month. A day the month lacks
    (31 in September) walks forward to the first month that has it. The
    year rides along only when the walk crosses December."""
    now = now or datetime.now()
    y, m = now.year, now.month
    if day < now.day or day > _cal.monthrange(y, m)[1]:
        for _ in range(3):
            m += 1
            if m > 12:
                m, y = 1, y + 1
            if day <= _cal.monthrange(y, m)[1]:
                break
    phrase = f"{day} {MONTHS[m - 1].capitalize()}"
    return phrase if y == now.year else f"{phrase} {y}"


def _normalise_date(date_str):
    """Normalise a raw date/time string before handing it to parsedatetime.

    Steps (in order):
      0. Bare day-of-month ("9", "9 at 14", "9 14") → "9 <Month>" - the
         current month, or the next one when that day is already past
         (Vex 2026-09-09: "assume 9th of current month"; parsedatetime
         read a bare "9" as 09:00 today, and a silent jump to next YEAR
         would be worse than next month)
      1. Weekend aliases → saturday
      2. "Xth of Month" → "X Month"
      3. Ordinal suffixes stripped: "21st" → "21"
      4. Month-name reordering / abbreviation expansion + 2-digit year
      5. DD/MM[-./][YY|YYYY] → 'D MonthName [YYYY]'
      6. Hour notation: 21h → 21:00
      7. "at N" (bare) → "at Nam" (N<12) or "at N:00" (N≥12)
      8. Bare hour at end of date phrase → am (N<12) or :00 (12-23)
    """
    s = date_str.strip()

    # 0. Bare day-of-month: "9" (optionally + a time: "9 at 14", "9 14").
    _bare = re.match(r'^(\d{1,2})(?=$|\s+at\b|\s+\d{1,2}(?::\d{2})?\s*$)', s)
    if _bare and 1 <= int(_bare.group(1)) <= 31:
        s = _bare_day_phrase(int(_bare.group(1))) + s[_bare.end():]

    # 1. Weekend aliases. Mid-weekend (Sat/Sun) "this weekend" means NOW -
    # "this saturday" would resolve to the PAST on a Sunday.
    _mid_wknd = datetime.now().weekday() >= 5
    s = re.sub(r'\bnext\s+weekend\b', 'next saturday', s, flags=re.IGNORECASE)
    s = re.sub(r'\bthis\s+weekend\b',
               'today' if _mid_wknd else 'this saturday', s, flags=re.IGNORECASE)
    s = re.sub(r'\bweekend\b',
               'today' if _mid_wknd else 'saturday', s, flags=re.IGNORECASE)

    # 2. "Xth of Month [...]" → "X Month [...]"
    s = re.sub(r'\b(\d{1,2})(?:st|nd|rd|th)\s+of\s+', r'\1 ', s, flags=re.IGNORECASE)

    # 3. Strip ordinal suffixes: 21st → 21, 1st → 1
    s = re.sub(r'\b(\d{1,2})(st|nd|rd|th)\b', r'\1', s, flags=re.IGNORECASE)

    # 4. Normalise "D MonthName [YYYY]" and "MonthName D [YYYY]"
    _month_pat = r'(?:' + '|'.join(
        re.escape(k) for k in sorted(_MONTH_MAP, key=len, reverse=True)
    ) + r')'

    def _expand_year(yr):
        if not yr:
            return ""
        yi = int(yr)
        return f" {yi + 2000 if yi < 100 else yi}"

    # Years must be 4-digit here: a 2-digit capture ate trailing bare HOURS
    # ("20 sep 14" scheduled in 2014). Bare trailing numbers fall through to
    # the hour rule (step 8) instead.
    s = re.sub(
        rf'\b(\d{{1,2}})\s+({_month_pat})(?:\s+(\d{{4}}))?\b',
        lambda m: f"{m.group(1)} {MONTHS[_MONTH_MAP[m.group(2).lower()]-1].capitalize()}"
                  + _expand_year(m.group(3)),
        s, flags=re.IGNORECASE,
    )
    # (?<!\d ) - after the day-first rewrite ("1 August 9") the month-first
    # rule must NOT re-match "August 9" and flip the day to 9.
    s = re.sub(
        rf'(?<!\d )\b({_month_pat})\s+(\d{{1,2}})(?:\s+(\d{{4}}))?\b',
        lambda m: f"{m.group(2)} {MONTHS[_MONTH_MAP[m.group(1).lower()]-1].capitalize()}"
                  + _expand_year(m.group(3)),
        s, flags=re.IGNORECASE,
    )

    # 5. DD/MM[-./][YY|YYYY] → 'D MonthName [YYYY]'
    m = re.match(r'^(\d{1,2})[/\-.](\d{1,2})(?:[/\-.](\d{2,4}))?(.*)$', s)
    if m:
        d, mo, yr, rest = m.groups()
        d, mo = int(d), int(mo)
        if 1 <= mo <= 12:
            month_name = MONTHS[mo - 1].capitalize()
            yr_part = _expand_year(yr)
            s = f"{d} {month_name}{yr_part}"
            if rest:
                # A trailing bare hour ("20/09 14") must become "at 14" NOW -
                # appended raw it reads as day-of-month/year downstream and
                # "20/09 14" resolved to Sept 14 instead of Sept 20 14:00.
                hr = re.fullmatch(r'\s+(\d{1,2}(?::\d{2})?)\s*', rest)
                s += f" at {hr.group(1)}" if hr else rest

    # 6. Hour notation: 21h → 21:00, 9h → 9:00. "in 2h" is a RELATIVE offset,
    # not an o'clock - expand it first or the rewrite destroys it (all-day
    # today instead of +2 hours).
    s = re.sub(r'\bin\s+(\d+)h\b', r'in \1 hours', s, flags=re.IGNORECASE)
    s = re.sub(r'\b(\d{1,2})h\b', lambda x: f"{x.group(1)}:00", s)

    # 7. "at N" with no am/pm/colon: N<12 → am, N≥12 → 24h
    def _at_conv(x):
        h = int(x.group(1))
        return f"at {h}am" if h < 12 else f"at {h}:00"
    s = re.sub(r'\bat\s+(\d{1,2})\b(?!\s*(?:am|pm|:|h\b))', _at_conv, s, flags=re.IGNORECASE)

    # 8. Bare hour at end of date phrase
    _DATE_PHRASE = (
        r'today|tomorrow|yesterday'
        r'|monday|tuesday|wednesday|thursday|friday|saturday|sunday'
        r'|january|february|march|april|may|june|july|august|september'
        r'|october|november|december'
        r'|next\s+\w+|this\s+\w+|in\s+\d+\s+\w+'
    )
    def _bare_hour(x):
        h = int(x.group(2))
        if h < 12:    return f"{x.group(1)} {h}am"
        elif h <= 23: return f"{x.group(1)} {h}:00"
        return x.group(0)
    # Month names in the phrase list + optional year: "20 September [2026] 14"
    # is 14:00 on Sept 20, not year 2014 / day 14.
    s = re.sub(
        rf'(\b(?:{_DATE_PHRASE})\b(?:\s+\d{{4}})?)\s+(\d{{1,2}})\s*$',
        _bare_hour, s, flags=re.IGNORECASE,
    )

    return s


# ── Parser ────────────────────────────────────────────────────────────────────
def parse_date(date_str):
    """Convert natural language date string → UTC ISO 8601 string or None.

    All-day dates (parsedatetime status 1) are stored as UTC midnight of the
    LOCAL calendar date - e.g. "today" on 21 May → "2026-05-21T00:00:00+0000"
    regardless of timezone.  TickTick reads the date portion directly.

    Timed dates (status 2/3) use DST-correct local→UTC conversion via
    time.mktime(), which applies the correct seasonal offset for the TARGET
    date (not today's offset).
    """
    if not date_str:
        return None
    try:
        import parsedatetime
        cal   = parsedatetime.Calendar()
        t, status = cal.parse(_normalise_date(date_str))
        if status == 0:
            return None
        dt_local = datetime(*t[:6])
        if status == 1:
            # All-day: encode the LOCAL calendar date as UTC midnight so
            # TickTick shows the correct day regardless of the user's timezone.
            return dt_local.strftime("%Y-%m-%dT00:00:00+0000")
        ts     = _time.mktime(dt_local.timetuple())
        dt_utc = datetime.utcfromtimestamp(ts).replace(tzinfo=_tz.utc)
        return dt_utc.strftime("%Y-%m-%dT%H:%M:%S+0000")
    except Exception:
        return None


def parse_date_status(date_str):
    """(parse_date(date_str), parsedatetime status) - status 0 = no date,
    1 = a date only, 2 = a time only, 3 = a date and a time.

    For a screen that must refuse ANY typed time: the ISO string alone
    cannot say, because a time that lands on UTC midnight ("2am" at UTC+2)
    encodes exactly like an all-day date. parse_date itself is untouched."""
    iso = parse_date(date_str)
    if not iso:
        return None, 0
    try:
        import parsedatetime
        _t, status = parsedatetime.Calendar().parse(_normalise_date(date_str))
    except Exception:
        status = 0
    if status not in (1, 2, 3):
        # parse_date read it a moment ago; fall back to what the ISO shows
        status = 1 if iso[11:19] == "00:00:00" else 3
    return iso, status


# ── Display helpers ───────────────────────────────────────────────────────────
def utc_to_local_display(iso_str):
    """'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM' in local time.

    All-day detection: UTC hour/min/sec == 0 (TickTick stores all-day dates as
    UTC midnight of the calendar date, regardless of timezone).
    """
    if not iso_str:
        return ""
    try:
        dt_utc = datetime(
            int(iso_str[0:4]), int(iso_str[5:7]), int(iso_str[8:10]),
            int(iso_str[11:13]), int(iso_str[14:16]), int(iso_str[17:19]),
            tzinfo=_tz.utc,
        )
        if dt_utc.hour == 0 and dt_utc.minute == 0 and dt_utc.second == 0:
            return iso_str[:10]          # "YYYY-MM-DD" - the TickTick calendar date
        local = dt_utc.astimezone()
        return local.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso_str[:10]


def utc_to_picker_display(iso_str):
    """'Fri, 22 May' or 'Fri, 22 May  14:30' in local time.

    All-day detection: UTC hour/min/sec == 0 (TickTick stores all-day dates as
    UTC midnight of the calendar date, regardless of timezone).
    """
    if not iso_str:
        return ""
    try:
        dt_utc = datetime(
            int(iso_str[0:4]), int(iso_str[5:7]), int(iso_str[8:10]),
            int(iso_str[11:13]), int(iso_str[14:16]), int(iso_str[17:19]),
            tzinfo=_tz.utc,
        )
        if dt_utc.hour == 0 and dt_utc.minute == 0 and dt_utc.second == 0:
            return dt_utc.strftime("%a, %-d %b")   # UTC date = TickTick calendar date
        local = dt_utc.astimezone()
        return local.strftime("%a, %-d %b  %H:%M")
    except Exception:
        return iso_str[:10]


def utc_to_long_display(iso_str):
    """'Thu, 21 May 2026' or 'Thu, 21 May 2026  14:30' - includes year for notifications."""
    if not iso_str:
        return ""
    try:
        dt_utc = datetime(
            int(iso_str[0:4]), int(iso_str[5:7]), int(iso_str[8:10]),
            int(iso_str[11:13]), int(iso_str[14:16]), int(iso_str[17:19]),
            tzinfo=_tz.utc,
        )
        if dt_utc.hour == 0 and dt_utc.minute == 0 and dt_utc.second == 0:
            return dt_utc.strftime("%a, %-d %b %Y")
        local = dt_utc.astimezone()
        return local.strftime("%a, %-d %b %Y  %H:%M")
    except Exception:
        return iso_str[:10]


# ── Shortcut list ─────────────────────────────────────────────────────────────
def build_date_shortcuts():
    """Build the dynamic date shortcut list.

    Returns a list of tuples: (parse_str, display_label [, extra_search_tags])
    Today's weekday → 'In a Week' instead of 'Next <Weekday>'.
    All remaining months of the current year are included.
    """
    today = datetime.now().strftime("%A").lower()   # e.g. "thursday"

    shortcuts = [
        ("today",             "Today"),
        ("tomorrow",          "Tomorrow"),
        ("in 2 days",         "In 2 Days"),          # discoverability hint for "in..." syntax
        (f"next {today}",     "In a Week"),           # dynamic: same weekday next week
        ("this weekend",      "This Weekend"),
    ]
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday"):
        if day == today:
            continue                                  # already covered as "In a Week"
        shortcuts.append((f"next {day}", f"Next {day.capitalize()}"))
    shortcuts += [
        ("next weekend", "Next Weekend"),
        ("in 2 weeks",   "In 2 Weeks"),
    ]

    # Month boundaries: end of current month, then start+end for every remaining month
    now  = datetime.now()
    y, m = now.year, now.month

    last_day = _cal.monthrange(y, m)[1]
    end_date = datetime(y, m, last_day)
    shortcuts.append((end_date.strftime("%-d %B %Y"), f"End of {end_date.strftime('%B')}", "month"))

    for mo in range(m + 1, 13):
        start_date = datetime(y, mo, 1)
        shortcuts.append((start_date.strftime("%-d %B %Y"), f"Start of {start_date.strftime('%B')}", "month"))
        last_day   = _cal.monthrange(y, mo)[1]
        end_date   = datetime(y, mo, last_day)
        shortcuts.append((end_date.strftime("%-d %B %Y"), f"End of {end_date.strftime('%B')}", "month"))

    return shortcuts
