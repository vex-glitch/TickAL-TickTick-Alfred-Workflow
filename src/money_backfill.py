"""🕰 Backfill a month of money the CRM never saw (pure: no network, no
dialogs). Vex 2026-10-02: a guest-spot month without the Mac left August
at one session; the fix by hand was a logbook with one entry per day from
the 💰 money-tracking note ("2026 August • MT - 3490"), hours set so the
month reads the hourly rate he knows he made. This module is that write
as a plan; Scripts/xact.py moneybackfill asks the three questions
(percentage, his cut, his rate) and performs it through crm_records.

THE MONEY NOTE HOLDS HIS CUT, NEVER THE CHARGED TOTAL (Vex 2026-11-30:
"it shows my cut as the total instead of double that it should be, and
my cut is twice as low"). Its title total and its day lines are what he
took home: "2026 October • MT - 2,550" is exactly the CRM's 🫵 for
October, "2026-11-07 Sat • 310" is half of the 620 charged that day. So
every figure read off a money note - and every figure he types at the
backfill's cut question - is a SHARE, and the entry's amount is grossed
up at the percentage he answers (gross: 310 at 50% → 620), carrying the
🫵 segment so the readers take exactly his cut back out. Until 2026-11-30
the note's figures went in as totals and the 🫵 chip halved them again.

The plan (plan_entries):
  * the month's money note found and its days add up to the cut typed →
    ONE ENTRY PER DAY with money, S1..Sn by date, amount = the day's cut
    grossed up, hours = cut / his rate rounded to the quarter hour (never
    under a quarter)
  * no note, or the note disagrees with the typed cut → ONE entry on the
    month's last day (today for the current month) carrying the whole
    cut grossed up, hours = cut / rate to the quarter hour
  * the CRM's OWN days stay the CRM's (`taken` = {day: his share} over the
    month's sessions in other logbooks): a note day the CRM already holds
    a session on is SKIPPED and reported (with a "differs" flag when the
    note's cut and the CRM's share disagree - flagged, never fixed), and
    a lump is reduced by what the CRM already holds that month; a plan
    with nothing left to add has no entries and the verb says so
Every entry is "### <day> · S<n> · <h>h<mm> · <amount> · 🫵 <pct>%", the
shape crm_records.ENTRY_RE already reads; the logbook is born under the
"Guest spot" customer, titled "Guest spot • <Month YYYY>", archived on its
last day. One logbook per month: a second backfill of the same month
REDOES it (Vex 2026-11-05: "I need to be able to adjust the entry more
than once in case I did it wrong") - the verb prefills the questions with
what the logbook holds (its percentage, its share, its share / hours as
the rate) and replaces its whole ## Sessions section in one write
(render_sessions here, crm_records.replace_sessions), so the money never
doubles and the month can be corrected any number of times.

Typed and titled amounts: "1,840" and "2.550" are thousands (a lone
separator grouping exact 3-digit blocks, the crm_records._num rule);
"75,5" and "250.50" are decimals; with both separators the last one is
the decimal ("3.490,50" = "3,490.50" = 3490.5). The title "MT - 1,840"
read as 1.84 until 2026-11-30 - the October 2026 guest-spot logbook was
born of that (2.55€).
"""
import calendar
import re
from collections import namedtuple
from datetime import date

CUSTOMER_NAME = "Guest spot"
DEFAULT_RATE = 75
MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")

# "\t* 3rd Mon - 275", "- 22nd Sat - 490", "* 1st - 20": a day ordinal,
# an optional weekday, a dash, the amount. Week sums ("::145::") and the
# title total never match (no ordinal).
_DAY_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(\d{1,2})\s*(?:st|nd|rd|th)\b[^-\d\n]*-\s*(-?\d[\d.,]*)\s*$",
    re.M)
# "- 2026-11-07 Sat • 310" (the notes since autumn 2026): an ISO day, an
# optional weekday, a bullet or dash, the amount; "- 2026-11-08 Sun • " (no
# amount yet) and the "**W2\=310**" week sums never match. The year and
# month must be the note's own.
_DAY_ISO_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(\d{4})-(\d{2})-(\d{2})(?:\s+[A-Za-z]+\.?)?\s*[•\-:]\s*(-?\d[\d.,]*)\s*$",
    re.M)
_TOTAL_RE = re.compile(r"MT\s*-\s*(\d[\d.,]*)", re.I)


def _num(s):
    """'1,840' / '2.550' (a lone separator grouping exact 3-digit blocks)
    are thousands; '75,5' / '250.50' decimals; with both separators the
    LAST one is the decimal ('3.490,50', '1,250.50'). None for no number."""
    s = (s or "").strip().replace(" ", "").rstrip(".,")
    if not s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = (s.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", s)
             else s.replace(",", "."))
    elif "." in s and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_amount(text):
    """The number in a typed answer: '3490', '3 490', '3490€', '1,840',
    '3.490,50' → float (the _num separator rules), None when there is
    none."""
    m = re.search(r"-?\d[\d.,\s]*", text or "")
    if not m:
        return None
    return _num(m.group(0))


def parse_day_amounts(content, year, month):
    """{day: HIS CUT} for every day line of a money-tracking note with
    money on it, both line shapes ("* 3rd Mon - 275" and "- 2026-11-07 Sat
    • 310"); zero days skipped, days the month does not have ignored, an
    ISO line of another month ignored."""
    out = {}
    last = calendar.monthrange(year, month)[1]
    for m in _DAY_RE.finditer(content or ""):
        d, amt = int(m.group(1)), _num(m.group(2))
        if 1 <= d <= last and amt:
            out[d] = out.get(d, 0.0) + amt
    for m in _DAY_ISO_RE.finditer(content or ""):
        if (int(m.group(1)), int(m.group(2))) != (year, month):
            continue
        d, amt = int(m.group(3)), _num(m.group(4))
        if 1 <= d <= last and amt:
            out[d] = out.get(d, 0.0) + amt
    return out


def note_total(title, content=""):
    """The note's own total: the ' MT - 3490' title tail, else the first
    '# ::3490::' line, else None."""
    m = _TOTAL_RE.search(title or "")
    if m:
        return _num(m.group(1))
    m = re.search(r"^#\s*::\s*(\d[\d.,]*)\s*::", content or "", re.M)
    return _num(m.group(1)) if m else None


def quarter_hours(amount, rate):
    """amount / rate rounded to the quarter hour, at least one quarter."""
    if not rate or rate <= 0:
        return 0.0
    return max(1, round(amount / rate * 4)) / 4.0


def duration_str(hours):
    """2.25 → '2h15' (the entry segment crm_records.dur_minutes reads)."""
    mins = int(round(hours * 60))
    return f"{mins // 60}h{mins % 60:02d}"


def fmt_amount(v):
    """'620', '191.67' - a plain number for the entry segment, never
    scientific notation, never a dangling zero."""
    v = float(v)
    if v == int(v):
        return f"{int(v)}"
    return f"{v:.2f}".rstrip("0").rstrip(".")


def gross(share, pct):
    """The charged total behind his cut at a percentage - what the entry's
    amount segment carries so the 🫵 readers take exactly the cut back
    out: 310 at 50% → 620, 115 at 60% → 191.67. Without a percentage
    (the cut off = it is all his) his cut IS the total."""
    if share is None:
        return None
    if not pct or pct >= 100:
        return float(share)
    return round(float(share) * 100.0 / pct, 2)


def month_label(year, month):
    return f"{MONTHS[month - 1][:3]} {year}"


def logbook_title(year, month):
    return f"{CUSTOMER_NAME} • {MONTHS[month - 1]} {year}"


Plan = namedtuple("Plan", "entries hours mode skipped held share")
Plan.__doc__ = """The backfill plan. entries = [(iso_day, marker, duration,
amount)] with amount = the day's cut grossed up; hours = Σ their hours;
mode = 'days' (the note's days carried the whole cut) or 'lump'; skipped =
[(day, note_cut, crm_share)] note days the CRM already holds a session on
(left to the CRM, flagged when the two disagree); held = Σ the CRM's own
share that month (what a lump is reduced by); share = the cut the entries
represent (0 when nothing is left to add)."""


def plan_entries(year, month, share, rate, days=None, today=None, pct=None,
                 taken=None):
    """The plan for a month: `share` = his cut for the month (typed, or
    the note's), `rate` = HIS €/h (hours = cut / rate to the quarter
    hour), `days` = {day: his cut} off the money note, `pct` = his
    percentage (the amounts are grossed up at it, None = all his),
    `taken` = {day: his share} the CRM already holds that month in other
    logbooks. 'days' mode when the note's days add up to the cut: one
    entry per money day the CRM does not hold, S1..Sn by date; else one
    lump on the month's last day (today for the current month) for the
    cut minus what the CRM holds. Pure; returns a Plan."""
    today = today or date.today()
    taken = taken or {}
    last = calendar.monthrange(year, month)[1]
    end = date(year, month, last)
    if (year, month) == (today.year, today.month):
        end = today
    held = sum(taken.values())
    if days and abs(sum(days.values()) - share) < 0.005:
        entries, hours, skipped, got, n = [], 0.0, [], 0.0, 0
        for d in sorted(days):
            if d in taken:
                skipped.append((d, days[d], taken[d]))
                continue
            n += 1
            h = quarter_hours(days[d], rate)
            hours += h
            got += days[d]
            entries.append((date(year, month, d).isoformat(), f"S{n}",
                            duration_str(h), fmt_amount(gross(days[d], pct))))
        return Plan(entries, hours, "days", skipped, held, got)
    gap = share - held
    if gap < 0.005:
        return Plan([], 0.0, "lump", [], held, 0.0)
    h = quarter_hours(gap, rate)
    return Plan([(end.isoformat(), "S1", duration_str(h),
                  fmt_amount(gross(gap, pct)))], h, "lump", [], held, gap)


def differs(skipped):
    """The skipped days whose note cut and CRM share disagree - the ones
    the toast names (flagged, never fixed: HANDOFF_CRM §3)."""
    return [(d, a, b) for d, a, b in skipped if abs(a - (b or 0.0)) >= 0.005]


def render_sessions(entries, first_text="", cut=None):
    """The ## Sessions body for a plan, as one string: a '### day · S<n> ·
    <dur> · <amount>' block per entry (the shape crm_records.ENTRY_RE
    reads), '· 🫵 60%' on every one when `cut` (the artist's percentage
    at that shop) is given, the first block carrying `first_text` under
    it, blocks a blank line apart - exactly what append_session would
    have written one entry at a time."""
    blocks = []
    for i, (day, marker, dur, amt) in enumerate(entries):
        b = f"### {day} · {marker} · {dur or '-'} · {amt or '-'}"
        if cut:
            b += f" · 🫵 {cut:g}%"
        if i == 0 and (first_text or "").strip():
            b += f"\n{first_text.strip()}"
        blocks.append(b)
    return "\n\n".join(blocks)


def month_choices(today=None, back=24):
    """[(year, month)] newest first, this month and `back` before it."""
    today = today or date.today()
    y, m = today.year, today.month
    out = []
    for _ in range(back + 1):
        out.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out
