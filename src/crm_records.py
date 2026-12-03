#!/usr/bin/env python3
"""
crm_records.py - per-customer notes + per-tattoo logbook notes (the
🗂️CRM • Records list). Pure content engine + API I/O; the UI lives in
browse.py (ctx:crmnew / crmdone / crmlog pickers) and xact.py (dialog verbs).

MODEL (agreed with Vex 2026-07-17):
- One CUSTOMER note per human (tag areas.CUSTOMER_TAG): contact line,
  ## Fun facts, ## Tattoos (one bullet per logbook: link + started/finished/
  paid chip), ## Notes (free-text log lines).
- One LOGBOOK note per tattoo PROJECT (tag areas.LOGBOOK_TAG, retagged
  areas.ARCHIVE_TAG when finished). The consultation is the FIRST entry of a
  fresh logbook, not a separate note kind - a lead converts in place. Header:
  customer link · Started/Finished dates, then a running Paid line.
  ## Sessions holds chronological entries, ## Notes free-text log lines.
- Entry header grammar (4 segments, "-" fills a skipped one):
      ### YYYY-MM-DD · S<n>|consultation · <duration> · <charged>
- Paid totals are RECOMPUTED from the session headers on every write (never
  incremented) - a hand-corrected amount self-heals both chips. The session
  count counts S-entries only (consultations aren't needle sessions).
- Links are native TickTick task links (how the app stores [[ ]] backlinks):
      [Title](https://ticktick.com/webapp/#p/<pid>/tasks/<tid>)
- Session tasks in the CRM calendar list are titled "<logbook link> S<n>" /
  "<logbook link> Consult" (marker is a SUFFIX; legacy prefix tolerated) -
  sessiondone parses the link back to its logbook, and dispatch suppresses
  the Prepare follow-up for S2+ titles.

Every write patches the caches the pickers read (all_notes / all_tasks /
project_data_{records}) so a fresh note is immediately pickable.
"""
import os
import re

import mdtext
import datetime

import config as cfg
import cache as cache_store
import areas
from api import TickTickAPI

LINK_RE = re.compile(
    r"\[([^\]]*)\]\(https://ticktick\.com/webapp/#p/(\w+)/tasks/(\w+)\)")
ENTRY_RE = re.compile(r"^### (\d{4}-\d{2}-\d{2}[^\n]*)$", re.M)
# Session tasks carry their marker as a SUFFIX ("<logbook link> S2",
# Vex ruling 2026-07-17); the prefix form is tolerated as legacy.
# ... optionally followed by the booking FORECAST tail ' - 400' (Vex
# 2026-09-08: a glance figure for the calendar, nothing else reads it).
# ... and, once the session is done, the AMOUNT tail ' [[80]]' - HIS CUT
# of what was charged (Vex 2026-12-03: "in the name of the task, there
# should be amount charged added as a number to the end. Separated by a
# space and inside double brackets like this [[300]]", then "When I said
# charged in the name [[160]], I meant my cut. So [[80]]"; cut_text
# computes it, the callers hand the figure in) - after the marker, after
# a forecast.
SESSION_MARKER_RE = re.compile(
    r"^(S\d+|Consult)\s|\b(S\d+|Consult)(?:\s*-\s*\d[\d.,]*\s*€?)?"
    r"(?:\s*\[\[[^\]]*\]\])?\s*$")
AMOUNT_TAIL_RE = re.compile(r"\s*\[\[([^\]]*)\]\]\s*$")


def title_forecast(title):
    """The ' - 400' forecast tail of a session-task title as text, else ''."""
    m = re.search(r"\b(?:S\d+|Consult)\s*-\s*(\d[\d.,]*\s*€?)"
                  r"(?:\s*\[\[[^\]]*\]\])?\s*$", title or "")
    return m.group(1).strip() if m else ""


def title_amount(title):
    """The '[[80]]' tail of a task title as text ('80'), else ''."""
    m = AMOUNT_TAIL_RE.search(title or "")
    return m.group(1).strip() if m else ""


def amount_text(charged):
    """An amount answer as the bare number: '300' from '300', '300€',
    '$300'; '1,840' → '1840'; '62,5' → '62.5'; None when there is no
    number in it (a gift, a blank). cut_text(charged, None)."""
    return cut_text(charged, None)


def cut_text(charged, percent):
    """HIS CUT of a charged answer as the bare number the title carries
    (Vex 2026-12-03: "When I said charged in the name [[160]], I meant my
    cut. So [[80]]"): the amount at `percent`, the percentage in force for
    the entry - its own 🫵 answer, else the logbook's last (last_cut), else
    the global crm_cut (cut_percent); None = the cut is off, the whole
    figure is his. '160' at 50 → '80', '450€' at 60 → '270', '62,5' at 50
    → '31.25', '300' at None → '300'; None when there is no number in it
    (a gift, a blank)."""
    v = _num(charged) if (charged or "").strip() else None
    if v is None:
        return None
    if percent is not None:
        v = v * percent / 100.0
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def title_with_amount(title, figure):
    """The session-task title wearing ' [[80]]' at the end - `figure` is
    what the tail carries, HIS CUT (the callers hand cut_text's answer; a
    charged total went in for one day, 2026-12-03, and Vex corrected it).
    An older amount tail goes, and so does the booking's forecast tail
    (' - 400': the real figure supersedes the expectation); no number in
    `figure` = the title with no amount tail at all (a gift says nothing,
    the forecast then stays). A title without a session marker comes back
    untouched - this never dresses a Prepare task."""
    t = (title or "").rstrip()
    if not title_marker(t):
        return title
    base = AMOUNT_TAIL_RE.sub("", t).rstrip()
    n = amount_text(figure)
    if n is None:
        return base
    base = re.sub(r"(\b(?:S\d+|Consult))\s*-\s*\d[\d.,]*\s*€?\s*$", r"\1",
                  base).rstrip()
    return f"{base} [[{n}]]"


def title_marker(title):
    """'S3' / 'Consult' from a session-task title (suffix, or legacy
    prefix), else None."""
    m = SESSION_MARKER_RE.search(title or "")
    return (m.group(1) or m.group(2)) if m else None


def title_snum(title):
    """The S-number of a session-task title, else None."""
    m = re.fullmatch(r"S(\d+)", title_marker(title) or "")
    return int(m.group(1)) if m else None

_API = None


def _api():
    global _API
    if _API is None:
        _API = TickTickAPI(cfg.get_token())
    return _API


def _today():
    return datetime.date.today().isoformat()


def task_link(pid, tid, title):
    # LINK_RE reads these back with [^\]]* for the label, so a title that is
    # itself a link would both render wrong and refuse to parse (2026-09-12)
    return mdtext.md_link(title, f"https://ticktick.com/webapp/#p/{pid}/tasks/{tid}")


def parse_first_link(text):
    """(title, pid, tid) of the first task link in text, or None."""
    m = LINK_RE.search(text or "")
    return (m.group(1), m.group(2), m.group(3)) if m else None


def is_session_task(title):
    """True ONLY for tasks the records flow minted: an S<n>/Consult marker
    AND a PARSEABLE records-list link (the same parse sessiondone unpacks -
    gate and consumer share one shape definition, so nothing that passes here
    can crash the unpack). Prepare follow-ups fail the marker (their titles
    start 'Prepare for …') - without this shape check they passed every
    session-task gate and sessiondone would complete them and write phantom
    entries into the logbook."""
    t = title or ""
    if not title_marker(t):
        return False
    hit = parse_first_link(t)
    # records_pids, not RECORDS_ID: a logbook living in a 🗄 year list
    # must not make ✅ Session done silently vanish (big-rock v2)
    return bool(hit) and hit[1] in areas.records_pids()


def _safe_name(name):
    """Customer/tattoo names ride Alfred-add prefill queries AND [title](url)
    links - strip the grammar/link-breaking characters at the single choke
    point (a ']' broke LINK_RE round-trips; # ~ ! * = & % > | trip the add
    parser's token triggers)."""
    # collapse the gap a stripped '&' or '(' leaves ('Skull  Snake' -
    # migration audit 2026-09-07 found five double-spaced titles)
    return re.sub(r"\s{2,}", " ",
                  re.sub(r'[\[\]()#~!*=&%>|"]', "", name or "")).strip()


def _ensure_tag(tag, parent=None):
    """Records tags become REAL tag entities like every other tag-writing
    path (dispatch._ensure_tags_exist: emoji-blind twin guard, v2-token
    best-effort, never blocks the write). parent nests a new tag (the
    📦crm<year> tags under 📦crmarchive)."""
    try:
        import dispatch as _disp
        _disp._ensure_tags_exist(
            [tag], parents={str(tag).lower(): parent} if parent else None)
    except Exception:
        pass


PERSON_RE = re.compile(r"^(?:👤|🎣)\s*")   # customer / lead note markers


def customer_display(cust):
    """'👤 Marko' / '🎣 Marko' → 'Marko' (note titles keep the marker,
    prose drops it)."""
    return PERSON_RE.sub("", (cust or {}).get("title") or "").strip()


def contact_of(cust):
    """(phone, mail, bday, insta) parsed from the 📞 header line ('-' → '')."""
    line = ((cust or {}).get("content") or "").split("\n", 1)[0]
    def seg(emoji):
        m = re.search(emoji + r"\s*([^·\n]*)", line)
        v = (m.group(1).strip() if m else "")
        return "" if v == "-" else v
    return seg("📞"), seg("✉️"), seg("🎂"), seg("📸")


def is_lead(note):
    return areas.LEAD_TAG in {str(t).lower() for t in ((note or {}).get("tags") or [])}


def customer_logbooks(cust_tid, include_archived=True):
    """This customer's logbooks (first content link points at them),
    open first."""
    tags = ([areas.LOGBOOK_TAG, areas.ARCHIVE_TAG] if include_archived
            else [areas.LOGBOOK_TAG])
    out, seen = [], set()
    for tag in tags:
        for lb in records_notes(tag):
            if lb["id"] in seen:
                continue
            hit = parse_first_link(lb.get("content") or "")
            if hit and hit[2] == cust_tid:
                seen.add(lb["id"])
                out.append(lb)
    return out


def lifetime(cust_tid):
    """(money_str, tattoo_count, session_count) across ALL the customer's
    logbooks - recomputed, like every money figure here."""
    total, sessions, sym, pre, k = 0.0, 0, "", False, 0
    for lb in customer_logbooks(cust_tid):
        k += 1
        t, n, s, p = _totals_raw(lb.get("content") or "")
        total += t
        sessions += n
        if not sym and s:
            sym, pre = s, p
    if k == 0 or (total == 0 and sessions == 0):
        return "-", k, sessions
    return _fmt_money(total, sym or "€", pre), k, sessions


def calendar_tasks_of(log_tid, open_only=False):
    """Every CRM-calendar task whose TITLE links this logbook - S<n>,
    Consult AND 'Prepare for …' follow-ups alike (no marker gate: the
    delete road wants the WHOLE trail). all_tasks is open-only by
    construction; open_only=False ALSO walks the v2-fed completed_tasks
    pool (60 days / 200 cap, sync.py - older completions are invisible),
    deduped by id. v1 delete works on completed tasks too (probe
    2026-07-28: gone from the completed listing; v1 GET still serves
    trashed tasks, so a GET is NOT a liveness oracle)."""
    pools = ("all_tasks",) if open_only else ("all_tasks", "completed_tasks")
    out, seen = [], set()
    for key in pools:
        for t in cache_store.get(key) or []:
            if ((t.get("_projectId") or t.get("projectId")) != areas.CRM_ID
                    or t.get("id") in seen
                    or f"/tasks/{log_tid})" not in (t.get("title") or "")):
                continue
            seen.add(t.get("id"))
            out.append(t)
    return out


def next_session_task(log_tid):
    """(local_date_str_or_'', marker, task) of the EARLIEST open calendar
    task linking this logbook, or None."""
    best = None
    for t in calendar_tasks_of(log_tid, open_only=True):
        due = t.get("dueDate") or t.get("startDate") or ""
        key = due or "9999"
        if best is None or key < best[0]:
            best = (key, due, t)
    if best is None:
        return None
    _, due, t = best
    day = ""
    if due:
        try:
            from filtering import utc_str_to_local_date
            day = utc_str_to_local_date(due)
        except Exception:
            day = due[:10]
    return day, (title_marker(t.get("title") or "") or ""), t


def dur_minutes(s):
    """Duration text → minutes: '3h'→180, '2h30'→150, '2.5h'→150, '90m'→90,
    '1:30'→90, bare '3'→180 (≤12 reads as hours, artists say '3'), bare
    '90'→90. None when unparseable."""
    s = (s or "").strip().lower().replace(",", ".")
    if not s or s == "-":
        return None
    m = re.fullmatch(r"(\d+):(\d{1,2})", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*h(?:ours?)?\s*(\d{1,2})?", s)
    if m:
        return int(float(m.group(1)) * 60) + (int(m.group(2)) if m.group(2) else 0)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:m|min|mins|minutes)", s)
    if m:
        return int(float(m.group(1)))
    m = re.fullmatch(r"\d+(?:\.\d+)?", s)
    if m:
        v = float(s)
        return int(v * 60) if v <= 12 else int(v)
    return None


def payments_sum(content):
    """(money_str_or_'', total_float) of 'payment'-marker entries only -
    the deposit-on-file chip."""
    total, sym, pre = 0.0, "", False
    for segs in _entries(content):
        if len(segs) > 1 and (segs[1] or "").lower() == "payment" and len(segs) > 3:
            v = _num(segs[3])
            if v is not None:
                total += v
                if not sym:
                    m = re.fullmatch(
                        r"\s*([^\d\s.,\-]{1,3})?\s*-?[\d.,]+\s*([^\d\s.,\-]{1,3})?\s*",
                        segs[3])
                    if m and (m.group(1) or m.group(2)):
                        sym, pre = ((m.group(1), True) if m.group(1)
                                    else (m.group(2), False))
    if not total:
        return "", 0.0
    return _fmt_money(total, sym or "€", pre), total


def note_age_days(note):
    """Days since the note was created - TickTick ids embed the unix time in
    their first 8 hex chars, so this needs no extra field."""
    try:
        born = int(str(note.get("id"))[:8], 16)
        return max(0, int((datetime.datetime.now().timestamp() - born) // 86400))
    except Exception:
        return None


def bday_next(bday_str):
    """Days until the next birthday, parsed leniently ('1990-01-05',
    '01-05', '5.1.', '5.1.1990'). None when unparseable."""
    s = (bday_str or "").strip()
    m = (re.fullmatch(r"(?:\d{4}-)?(\d{1,2})-(\d{1,2})", s)
         or re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(?:\d{4})?", s))
    if not m:
        return None
    if "." in s:
        day, month = int(m.group(1)), int(m.group(2))
    else:
        month, day = int(m.group(1)), int(m.group(2))
    try:
        today = datetime.date.today()
        nxt = datetime.date(today.year, month, day)
        if nxt < today:
            nxt = datetime.date(today.year + 1, month, day)
        return (nxt - today).days
    except ValueError:
        return None


def monthly_stats():
    """{ 'YYYY-MM': (total_float, session_count, sym, pre) } across EVERY
    records logbook (open + archived) - the stats screen's data."""
    out = {}
    seen = set()
    for tag in (areas.LOGBOOK_TAG, areas.ARCHIVE_TAG):
        for lb in records_notes(tag):
            if lb["id"] in seen:
                continue
            seen.add(lb["id"])
            for m in ENTRY_RE.finditer(lb.get("content") or ""):
                segs = [s.strip() for s in m.group(1).split("·")]
                month = segs[0][:7]
                total, n, sym, pre = out.get(month, (0.0, 0, "", False))
                if len(segs) > 1 and re.fullmatch(r"S\d+", segs[1] or ""):
                    n += 1
                if len(segs) > 3:
                    v = _num(segs[3])
                    if v is not None:
                        total += v
                        if not sym:
                            s2 = re.fullmatch(
                                r"\s*([^\d\s.,\-]{1,3})?\s*-?[\d.,]+\s*([^\d\s.,\-]{1,3})?\s*",
                                segs[3])
                            if s2 and (s2.group(1) or s2.group(2)):
                                sym, pre = ((s2.group(1), True) if s2.group(1)
                                            else (s2.group(2), False))
                out[month] = (total, n, sym, pre)
    return out


def all_entries():
    """Every session-entry across every logbook (open + archived), flat:
    [(date_str, is_needle_session, amount_or_None, sym, pre, minutes,
    share)] - the money screens aggregate date ranges over this. `share` =
    the artist's share of the amount at the entry's own percentage
    (entries_cut), None when there is no amount or the cut is off."""
    out = []
    seen = set()
    for tag in (areas.LOGBOOK_TAG, areas.ARCHIVE_TAG):
        for lb in records_notes(tag):
            if lb["id"] in seen:
                continue
            seen.add(lb["id"])
            for segs, pct in entries_cut(lb.get("content") or ""):
                is_s = bool(len(segs) > 1
                            and re.fullmatch(r"S\d+", segs[1] or ""))
                amt, sym, pre = None, "", False
                if len(segs) > 3:
                    amt = _num(segs[3])
                    if amt is not None:
                        s2 = re.fullmatch(
                            r"\s*([^\d\s.,\-]{1,3})?\s*-?[\d.,]+\s*([^\d\s.,\-]{1,3})?\s*",
                            segs[3])
                        if s2 and (s2.group(1) or s2.group(2)):
                            sym, pre = ((s2.group(1), True) if s2.group(1)
                                        else (s2.group(2), False))
                mins = dur_minutes(segs[2]) if len(segs) > 2 else None
                if len(segs) > 3 and is_gratis(segs[3]):
                    mins = None   # gratis: hours invisible to rate math
                out.append((segs[0], is_s, amt, sym, pre, mins,
                            share_of(amt, pct)))
    return out


def cut_percent():
    """Artist's share of charged amounts (crm_cut env var, percent). Default
    50 (Vex's split). <=0 or >=100 disables the 🫵 chip entirely (100 =
    it's all yours anyway, nothing to show)."""
    try:
        v = float(os.environ.get("crm_cut", "50"))
    except ValueError:
        v = 50.0
    return v if 0 < v < 100 else None


def cut_chip(raw_total, money_str="", share=None, percent=None):
    """' · 🫵 3975€' - the artist's share, appended after money totals.
    `share` = the sum of the entries' own shares (sum_share / _share_raw:
    each entry at ITS percentage, 2026-11-05) - the figure every money
    screen passes now; without it the total at `percent` (a logbook's
    percentage in force), else at the global crm_cut. Currency symbol
    recovered from the formatted total it follows."""
    sym = re.sub(r"[-\d.,\s]", "", money_str or "") or "€"
    pre = bool(sym) and (money_str or "").strip().startswith(sym)
    if share is None:
        p = cut_percent() if percent is None else percent
        if not p or not raw_total:
            return ""
        share = raw_total * p / 100.0
    if not share:
        return ""
    return f" · 🫵 {_fmt_money(share, sym, pre)}"


def cut_rate_chip(rate, sym="€", share_rate=None):
    """' · 🫵 ~60€/h' - the artist's share of an hourly rate. Without it the
    €/h reads double what actually lands in the pocket (Vex catch
    2026-07-21). `share_rate` = the share per hour computed off the
    entries' own percentages; without it the global cut applies."""
    if share_rate is None:
        p = cut_percent()
        if not p or not rate:
            return ""
        share_rate = rate * p / 100.0
    if not share_rate:
        return ""
    return f" · 🫵 ~{int(share_rate)}{sym}/h"


def sum_entries(entries, start=None, end=None):
    """(money_str, session_count, hours_float, raw_total) over entries whose
    date is in [start, end] (ISO date strings, inclusive; None = unbounded)."""
    total, n, sym, pre, mins = 0.0, 0, "", False, 0
    for row in entries:
        date, is_s, amt, s, p, mm = row[:6]     # the 7th (share) is sum_share's
        if (start and date < start) or (end and date > end):
            continue
        if is_s:
            n += 1
            if mm:
                mins += mm
        if amt is not None:
            total += amt
            if not sym and s:
                sym, pre = s, p
    hours = round(mins / 60.0, 1)
    if total == 0 and n == 0:
        return "-", 0, hours, 0.0
    return _fmt_money(total, sym or "€", pre), n, hours, total


def sum_share(entries, start=None, end=None):
    """Σ the artist's share over the entries dated in [start, end] (ISO
    strings, inclusive, None = unbounded), each at ITS percentage
    (all_entries' 7th field); None when none carries one (the cut is off,
    or an old 6-tuple ledger)."""
    total, any_ = 0.0, False
    for row in entries:
        if (start and row[0] < start) or (end and row[0] > end):
            continue
        share = row[6] if len(row) > 6 else None
        if share is not None:
            total += share
            any_ = True
    return total if any_ else None


def lifetime_raw(cust_tid):
    """Numeric lifetime total for sorting the money-per-customer view."""
    total = 0.0
    for lb in customer_logbooks(cust_tid):
        t, _n, _s, _p = _totals_raw(lb.get("content") or "")
        total += t
    return total


def lifetime_share(cust_tid):
    """The artist's share across ALL the customer's logbooks, each entry at
    its percentage; None when no entry carries one."""
    total, any_ = 0.0, False
    for lb in customer_logbooks(cust_tid):
        sh = _share_raw(lb.get("content") or "")
        if sh is not None:
            total += sh
            any_ = True
    return total if any_ else None


def note_created_date(note):
    """ISO creation date from the id-embedded timestamp."""
    try:
        return datetime.date.fromtimestamp(
            int(str(note.get("id"))[:8], 16)).isoformat()
    except Exception:
        return None


def _amount_of(segs):
    """(amount_float_or_None, sym, pre) from an entry's charged segment."""
    if len(segs) < 4:
        return None, "", False
    seg = (segs[3] or "").replace("\u2212", "-")    # "−100": a refund, not a symbol
    v = _num(seg)
    if v is None:
        return None, "", False
    m = re.fullmatch(
        r"\s*([^\d\s.,\-]{1,3})?\s*-?[\d.,]+\s*([^\d\s.,\-]{1,3})?\s*",
        seg)
    if m and (m.group(1) or m.group(2)):
        return v, (m.group(1) or m.group(2)), bool(m.group(1))
    return v, "", False


def entries_detailed():
    """Every entry with its logbook + customer attribution - the stats/CSV
    feed. [{date, marker, is_s, amount, sym, pre, minutes, lb, cust_tid,
    cust_title}]"""
    out, seen = [], set()
    for tag in (areas.LOGBOOK_TAG, areas.ARCHIVE_TAG):
        for lb in records_notes(tag):
            if lb["id"] in seen:
                continue
            seen.add(lb["id"])
            hit = parse_first_link(lb.get("content") or "")
            cust_tid = hit[2] if hit else ""
            cust_title = PERSON_RE.sub("", hit[0]).strip() if hit else ""
            for segs, pct in entries_cut(lb.get("content") or ""):
                marker = segs[1] if len(segs) > 1 else ""
                amt, sym, pre = _amount_of(segs)
                out.append({
                    "date": segs[0][:10], "marker": marker,
                    "is_s": bool(re.fullmatch(r"S\d+", marker or "")),
                    "amount": amt, "sym": sym, "pre": pre,
                    "minutes": dur_minutes(segs[2]) if len(segs) > 2 else None,
                    "gratis": len(segs) > 3 and is_gratis(segs[3]),
                    "cut": pct, "share": share_of(amt, pct),
                    "lb": lb, "cust_tid": cust_tid, "cust_title": cust_title,
                })
    return out


def period_kpis(start, end):
    """The dashboard numbers for [start, end] (ISO inclusive, None = open):
    money/hours/rate/sessions, new + returning + active customers, tattoos
    started/finished, top customer. Everything recomputed from the logbook
    entries - there is no ledger to drift."""
    ents = entries_detailed()
    def in_p(d):
        return d and (not start or d >= start) and (not end or d <= end)
    money, mins, sessions = 0.0, 0, 0
    share, any_share = 0.0, False
    sym, pre = "", False
    per_cust, active, first_s = {}, set(), {}
    for e in ents:
        if e["is_s"] and e["cust_tid"]:
            f = first_s.get(e["cust_tid"])
            if f is None or e["date"] < f:
                first_s[e["cust_tid"]] = e["date"]
    for e in ents:
        if not in_p(e["date"]):
            continue
        if e["amount"] is not None:
            money += e["amount"]
            if e.get("share") is not None:
                share += e["share"]
                any_share = True
            if not sym and e["sym"]:
                sym, pre = e["sym"], e["pre"]
            if e["cust_tid"]:
                prev = per_cust.get(e["cust_tid"], (0.0, e["cust_title"]))
                per_cust[e["cust_tid"]] = (prev[0] + e["amount"],
                                           e["cust_title"] or prev[1])
        if e["is_s"]:
            sessions += 1
            if not e.get("gratis"):   # gratis hours don't dilute the rate
                mins += e["minutes"] or 0
            if e["cust_tid"]:
                active.add(e["cust_tid"])
    returning = sum(1 for c in active
                    if (first_s.get(c) or "9999") < (start or "0000"))
    new_cust = 0
    seen_c = set()
    for c in records_notes(areas.CUSTOMER_TAG) + records_notes(areas.LEAD_TAG):
        if c["id"] in seen_c:
            continue
        seen_c.add(c["id"])
        if in_p(note_created_date(c)):
            new_cust += 1
    finished = started = 0
    seen_l = set()
    for tag in (areas.LOGBOOK_TAG, areas.ARCHIVE_TAG):
        for lb in records_notes(tag):
            if lb["id"] in seen_l:
                continue
            seen_l.add(lb["id"])
            c = lb.get("content") or ""
            mf = re.search(r"Finished (\d{4}-\d{2}-\d{2})", c)
            ms = re.search(r"Started (\d{4}-\d{2}-\d{2})", c)
            if mf and in_p(mf.group(1)):
                finished += 1
            if ms and in_p(ms.group(1)):
                started += 1
    hours = round(mins / 60.0, 1)
    top = max(per_cust.items(), key=lambda kv: kv[1][0]) if per_cust else None
    return {
        "money": money, "sym": sym or "€", "pre": pre, "hours": hours,
        "share": share if any_share else None,
        "sessions": sessions, "rate": (money / hours) if hours else None,
        "new_customers": new_cust, "returning": returning,
        "active_customers": len(active), "finished": finished,
        "started": started,
        "top": ({"tid": top[0], "money": top[1][0], "name": top[1][1]}
                if top else None),
    }


def last_duration(content):
    """The most recent S-entry's duration text ('' when none) - the
    Session-done duration default."""
    out = ""
    for segs in _entries(content):
        if (len(segs) > 2 and segs[2] and segs[2] != "-"
                and re.fullmatch(r"S\d+", (segs[1] if len(segs) > 1 else "") or "")):
            out = segs[2]
    return out


def last_setup(content):
    """The most recent 'Setup:' line from the session entries ('' when none)
    - needles/inks/machine memory surfaced before the next session."""
    hits = re.findall(r"^Setup: (.+)$", content or "", re.M)
    return hits[-1].strip() if hits else ""


def last_next(content):
    """The most recent 'Next:' line from the session entries ('' when none)
    - what the last session left for the next one, surfaced as the
    Session-done 'What is next?' default."""
    hits = re.findall(r"^Next: (.+)$", content or "", re.M)
    return hits[-1].strip() if hits else ""


def unapplied_deposit(content):
    """Money already in hand that the NEXT session's price absorbs: the sum
    of 'payment' entries logged AFTER the last S<n> entry (all of them when
    no session is logged yet). Floor 0 - a refund never turns into a
    surcharge. Vex ruling 2026-09-08: "if I say 400 and a deposit of 100
    was previously logged, the price is still 400, not 500"."""
    total = 0.0
    for segs in _entries(content):
        mk = (segs[1] if len(segs) > 1 else "") or ""
        if re.fullmatch(r"S\d+", mk):
            total = 0.0          # the session absorbed what came before
            continue
        if mk.lower() == "payment" and len(segs) > 3:
            v = _num(segs[3])
            if v is not None:
                total += v
    return max(total, 0.0)


def unapplied_deposit_text(content):
    """unapplied_deposit as display text in the logbook's currency, '' when
    nothing is on file."""
    dep = unapplied_deposit(content)
    if dep <= 0:
        return ""
    sym, pre = money_sym(content)
    return _fmt_money(dep, sym, pre)


def money_sym(content):
    """(sym, is_prefix) the logbook writes money in - the first symbol its
    entries carry, € suffix when none."""
    _t, _n, sym, pre = _totals_raw(content)
    return (sym, pre) if sym else ("€", False)


def session_charge(content, answer):
    """The Charged answer IS the session PRICE (Vex ruling 2026-09-08).
    Returns (charged_segment, audit_line): the amount the entry logs =
    price minus the unapplied deposit (floor 0), and
    '(price 400€ · 100€ deposit applied)' so the header stays auditable -
    Paid totals (S entries + payments) then equal the prices. Gratis,
    blank and non-numeric answers pass through untouched with no line;
    so does a price when no deposit is on file."""
    a = (answer or "").strip()
    price = _num(a)
    if not a or is_gratis(a) or price is None:
        return a, ""
    dep = unapplied_deposit(content)
    if dep <= 0:
        return a, ""
    sym, pre = _seg_sym(a)
    if not sym:
        sym, pre = money_sym(content)
    logged = max(price - dep, 0.0)
    return (_fmt_money(logged, sym, pre),
            f"(price {_fmt_money(price, sym, pre)} · "
            f"{_fmt_money(dep, sym, pre)} deposit applied)")


def quote_remainder(content):
    """Open remainder against the quote as display text ('' when no quote or
    settled) - the Session-done charged default. Counted in PRICES: the
    money logged so far minus the deposit not yet absorbed by a session
    (that deposit is subtracted from the next session's price, so the
    quote is still open for it)."""
    q = quoted_of(content)
    if q is None:
        return ""
    total, _n, sym, pre = _totals_raw(content)
    rem = q[0] - (total - unapplied_deposit(content))
    return _fmt_money(rem, sym or "€", pre) if rem > 0 else ""


def _link_text_pat(target_tid):
    return re.compile(r"\[([^\]]*)\](\(https://ticktick\.com/webapp/#p/\w+/tasks/"
                      + re.escape(target_tid) + r"\))")


def _ripple_task_link_text(target_tid, new_text):
    """Open CRM task titles linking target_tid get their link TEXT swapped
    (links resolve by id - this is display consistency, best-effort)."""
    api = _api()
    pat = _link_text_pat(target_tid)
    pool = cache_store.get("all_tasks") or []
    for t in pool:
        if ((t.get("_projectId") or t.get("projectId")) == areas.CRM_ID
                and t.get("status", 0) == 0
                and f"/tasks/{target_tid})" in (t.get("title") or "")):
            new_t = pat.sub(lambda m: f"[{new_text}]{m.group(2)}",
                            t.get("title") or "")
            if new_t != t.get("title"):
                try:
                    live = api.get_task(areas.CRM_ID, t["id"])
                    api.update_task(t["id"], areas.CRM_ID, current=live,
                                    title=new_t)
                    t["title"] = new_t
                except Exception:
                    pass
    cache_store.set("all_tasks", pool)


def _swap_link_text_in_note(note_tid, target_tid, new_text):
    """Same swap inside a records note's content."""
    try:
        api = _api()
        live = get_note(note_tid)
        pat = _link_text_pat(target_tid)
        new_c = pat.sub(lambda m: f"[{new_text}]{m.group(2)}",
                        live.get("content") or "")
        if new_c != (live.get("content") or ""):
            api.update_task(note_tid, live["projectId"], current=live,
                            content=new_c)
            _patch_cache(note_tid, content=new_c)
    except Exception:
        pass


def rename_logbook(log_tid, new_tattoo):
    """Rename the tattoo with full ripple: note title, customer bullet,
    every open task's link text."""
    api = _api()
    lb = get_note(log_tid)
    old = lb.get("title") or ""
    m = re.match(r"^((?:🎨|🏛️) .*? • )", old)
    new_title = (m.group(1) if m else "🎨 ") + _safe_name(new_tattoo)
    api.update_task(log_tid, lb["projectId"], current=lb, title=new_title)
    _patch_cache(log_tid, title=new_title)
    _ripple_task_link_text(log_tid, new_title)
    sync_customer_bullet({**lb, "title": new_title})
    return new_title


def rename_customer(cust_tid, new_name):
    """Rename the human with full ripple: customer note, every logbook title
    carrying the old name, the links inside them, open task link texts."""
    api = _api()
    cust = get_note(cust_tid)
    old_disp = customer_display(cust)
    new_disp = _safe_name(new_name)
    # Keep whichever person marker the note wears (🎣 lead vs 👤 customer).
    old_mark = "🎣" if (cust.get("title") or "").startswith("🎣") else "👤"
    new_title = f"{old_mark} {new_disp}"
    api.update_task(cust_tid, cust["projectId"], current=cust, title=new_title)
    _patch_cache(cust_tid, title=new_title)
    for lb in customer_logbooks(cust_tid):
        _swap_link_text_in_note(lb["id"], cust_tid, new_title)
        lt = lb.get("title") or ""
        emo = next((e for e in ("🎨", "🏛️")
                    if old_disp and lt.startswith(f"{e} {old_disp} • ")), None)
        if emo:
            tattoo_part = lt[len(f"{emo} {old_disp} • "):]
            new_lt = f"{emo} {new_disp} • {tattoo_part}"
            try:
                live_lb = get_note(lb["id"])
                api.update_task(lb["id"], live_lb["projectId"],
                                current=live_lb, title=new_lt)
                _patch_cache(lb["id"], title=new_lt)
                _ripple_task_link_text(lb["id"], new_lt)
                sync_customer_bullet({**live_lb, "title": new_lt})
            except Exception:
                pass
    return new_title


def reopen_logbook(log_pid, log_tid):
    """Touch-up: archived → active again (Finished cleared, retagged, 🏛️
    back to 🎨), with a dated trace line. The next Session-done final
    archives it back."""
    api = _api()
    lb, log_pid = locate(log_tid, log_pid)
    content = re.sub(r"Finished \S+", "Finished -",
                     lb.get("content") or "", count=1)
    content = _append_under(content, "## Notes",
                            f"- {_today()} - reopened (touch-up)", blank=False)
    _ensure_tag(areas.LOGBOOK_TAG)
    tags = [t for t in _year_tags_stripped(lb.get("tags") or [])
            if str(t).lower() not in (areas.LOGBOOK_TAG, areas.ARCHIVE_TAG)] \
        + [areas.LOGBOOK_TAG]
    title = lb.get("title") or ""
    fields = {"content": content, "tags": tags}
    if title.startswith("🏛️ "):
        fields["title"] = "🎨 " + title[len("🏛️ "):]
    api.update_task(log_tid, log_pid, current=lb, **fields)
    _patch_cache(log_tid, **fields)
    # home again: out of the archive list (Vex 2026-09-09)
    new_pid = unarchive_note(log_tid, live={**lb, **fields,
                                            "projectId": log_pid})
    if "title" in fields:
        _ripple_task_link_text(log_tid, fields["title"])
    sync_customer_bullet({**lb, "content": content,
                          "title": fields.get("title") or title,
                          "projectId": new_pid, "_projectId": new_pid})
    return {**lb, "content": content, "tags": tags,
            "title": fields.get("title") or title,
            "projectId": new_pid, "_projectId": new_pid}


def convert_lead(cust):
    """Lead → customer (first booking, or explicit). RMW retag + mirrors;
    the 🎣 marker becomes 👤 and any logbook links follow suit."""
    if not is_lead(cust):
        return cust
    api = _api()
    live = get_note(cust["id"])
    tags = [t for t in (live.get("tags") or [])
            if str(t).lower() not in (areas.LEAD_TAG, areas.CUSTOMER_TAG)] \
        + [areas.CUSTOMER_TAG]
    _ensure_tag(areas.CUSTOMER_TAG)
    fields = {"tags": tags}
    title = live.get("title") or ""
    if title.startswith("🎣 "):
        fields["title"] = "👤 " + title[len("🎣 "):]
    api.update_task(cust["id"], live["projectId"], current=live, **fields)
    _patch_cache(cust["id"], **fields)
    if "title" in fields:
        for lb in customer_logbooks(cust["id"]):
            try:
                _swap_link_text_in_note(lb["id"], cust["id"], fields["title"])
            except Exception:
                pass
    return {**cust, **fields}


# ── cache mirrors (same pattern as dispatch.py's create path) ───────────────

def _inject_cache(task):
    """Make a fresh records note visible to the pickers before the next sync."""
    try:
        entry = dict(task)
        pid = task.get("projectId") or areas.RECORDS_ID
        entry["_projectId"] = pid
        pname = next((p.get("name") for p in
                      (cache_store.get("projects") or [])
                      if p.get("id") == pid), None)
        entry["_projectName"] = pname or areas.records_list_name()
        entry["tags"] = list(dict.fromkeys(
            str(t).lower() for t in (task.get("tags") or [])))
        for key, newest_first in (("all_notes", True), ("all_tasks", False)):
            pool = [t for t in (cache_store.get(key) or [])
                    if t.get("id") != task.get("id")]
            pool.insert(0, entry) if newest_first else pool.append(entry)
            cache_store.set(key, pool)
        pd_key = f"project_data_{pid}"
        pd = cache_store.get(pd_key)
        if pd is not None:
            pd = dict(pd)
            pd["tasks"] = ([t for t in pd.get("tasks", [])
                            if t.get("id") != task.get("id")] + [entry])
            cache_store.set(pd_key, pd)
    except Exception:
        pass   # cache mirrors are best-effort; the hourly sync heals them


def _patch_cache(tid, **fields):
    """Mirror content/tag updates into every cache that holds the note -
    all_notes / all_tasks and the project_data pool of EVERY records
    list (a note lives in Records OR the archive list)."""
    try:
        if "tags" in fields:
            fields = dict(fields, tags=list(dict.fromkeys(
                str(t).lower() for t in (fields["tags"] or []))))
        for key in ("all_notes", "all_tasks"):
            pool = cache_store.get(key) or []
            hit = False
            for t in pool:
                if t.get("id") == tid:
                    t.update(fields); hit = True
            if hit:
                cache_store.set(key, pool)
        for pid in areas.records_pids():
            pd_key = f"project_data_{pid}"
            pd = cache_store.get(pd_key)
            if pd is None:
                continue
            pd = dict(pd)
            hit = False
            for t in pd.get("tasks", []):
                if t.get("id") == tid:
                    t.update(fields); hit = True
            if hit:
                cache_store.set(pd_key, pd)
    except Exception:
        pass


# ── where does a records note live? (ONE archive list, 2026-09-09) ────────
# A note is in Records OR the archive list (OR a legacy year list). Every
# read/write road resolves the pid HERE instead of assuming RECORDS_ID:
# the open API 404s a GET with the wrong pid and answers an update with
# an empty body (probe 2026-09-09) - loud, but every road died on an
# archived note until this.

def pid_of(note_or_tid):
    """The list a records note lives in, from the note dict or the cache;
    RECORDS_ID when unknown."""
    n = note_or_tid if isinstance(note_or_tid, dict) \
        else (cache_store.find_task(str(note_or_tid)) or {})
    return (n.get("_projectId") or n.get("projectId") or areas.RECORDS_ID)


def locate(tid, hint=None):
    """(live_note, pid): the live read tried at the hinted pid, the cached
    pid, then every other records pid. Raises the last error when the
    note is nowhere."""
    api = _api()
    tried, last = [], None
    for pid in (hint, pid_of(tid), *areas.records_pids()):
        if not pid or pid in tried:
            continue
        tried.append(pid)
        try:
            live = api.get_task(pid, tid)
            if live.get("projectId") and live["projectId"] != pid:
                pid = live["projectId"]
            return live, pid
        except Exception as e:
            last = e
    raise last or KeyError(tid)


def get_note(tid, hint=None):
    """Live records note wherever it lives (projectId set)."""
    live, pid = locate(tid, hint)
    live.setdefault("projectId", pid)
    return live


def _move_cache(tid, new_pid):
    """Mirror a list move: the note's pid fields in both pools, and the
    entry hops between the project_data pools that are cached."""
    try:
        pname = next((p.get("name") for p in
                      (cache_store.get("projects") or [])
                      if p.get("id") == new_pid), None) or ""
        entry = None
        for key in ("all_notes", "all_tasks"):
            pool = cache_store.get(key) or []
            hit = False
            for t in pool:
                if t.get("id") == tid:
                    t["projectId"] = t["_projectId"] = new_pid
                    if pname:
                        t["_projectName"] = pname
                    t.pop("columnId", None)
                    entry = entry or dict(t)
                    hit = True
            if hit:
                cache_store.set(key, pool)
        for pid in areas.records_pids():
            pd_key = f"project_data_{pid}"
            pd = cache_store.get(pd_key)
            if pd is None:
                continue
            pd = dict(pd)
            tasks = [t for t in pd.get("tasks", []) if t.get("id") != tid]
            if pid == new_pid and entry is not None:
                tasks.append(entry)
            if len(tasks) != len(pd.get("tasks", [])) or pid == new_pid:
                pd["tasks"] = tasks
                cache_store.set(pd_key, pd)
    except Exception:
        pass


def records_notes(tag=None):
    """Open cached notes living in the records list, newest first,
    optionally filtered by a (lower-form) tag."""
    rids = areas.records_pids()
    out = []
    for n in cache_store.get("all_notes") or []:
        if (n.get("_projectId") or n.get("projectId")) not in rids:
            continue
        if n.get("status", 0) != 0:
            continue
        if tag and tag not in {str(t).lower() for t in (n.get("tags") or [])}:
            continue
        out.append(n)
    return out


# ── content engine (pure string work - unit-testable) ───────────────────────

def _append_under(content, heading, block, blank=True):
    """Insert block at the END of heading's section (before the next '## ').
    blank=True separates from existing body with one empty line (### entries);
    blank=False joins directly (bullet lists). Missing heading → appended at
    the end of the note. Returns the new content."""
    lines = (content or "").split("\n")
    idx = next((i for i, l in enumerate(lines) if l.strip() == heading), None)
    ins = block.split("\n")
    if idx is None:
        base = (content or "").rstrip("\n")
        head = (base + "\n\n") if base else ""
        return head + heading + "\n\n" + block + "\n"
    end = idx + 1
    while end < len(lines) and not lines[end].startswith("## "):
        end += 1
    last = end                       # first line AFTER the real section body
    while last > idx + 1 and not lines[last - 1].strip():
        last -= 1
    body = lines[idx + 1:last]
    sep = [""] if (not body or blank) else []
    tail = lines[end:]
    out = lines[:idx + 1] + body + sep + ins + ([""] if tail else [""])
    return "\n".join(out + tail).rstrip("\n") + "\n"


def _set_section(content, heading, body):
    """PURE: the section under `heading` (a '## ' line) REPLACED by `body`
    - everything up to the next '## ' goes, the rest of the note is
    untouched; a note without the heading gets it appended. The 🕰
    re-backfill rewrites ## Sessions this way (2026-11-05)."""
    lines = (content or "").split("\n")
    idx = next((i for i, l in enumerate(lines) if l.strip() == heading), None)
    if idx is None:
        return _append_under(content, heading, body)
    end = idx + 1
    while end < len(lines) and not lines[end].startswith("## "):
        end += 1
    tail = lines[end:]
    out = lines[:idx + 1] + [""] + (body or "").rstrip("\n").split("\n") + [""]
    return "\n".join(out + tail).rstrip("\n") + "\n"


def _num(s):
    """First number in s as float. EU and US separators both tolerated:
    1.250,50 / 1,250.50 / 250,50 / 1.250 / 250.50 all parse right - with
    both separators present the LAST one is the decimal; a lone separator
    grouping exact 3-digit blocks is a thousands separator."""
    m = re.search(r"-?\d[\d.,]*", (s or "").replace("\u2212", "-"))   # "−100" is a refund
    if not m:
        return None
    v = m.group(0).rstrip(".,")
    if "," in v and "." in v:
        if v.rfind(",") > v.rfind("."):
            v = v.replace(".", "").replace(",", ".")
        else:
            v = v.replace(",", "")
    elif "," in v:
        v = (v.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", v)
             else v.replace(",", "."))
    elif "." in v:
        v = v.replace(".", "") if re.fullmatch(r"\d{1,3}(\.\d{3})+", v) else v
    try:
        return float(v)
    except ValueError:
        return None


def _entries(content):
    """Session headers as segment lists: ['2026-07-17', 'S1', '3h', '250€']."""
    return [[s.strip() for s in m.group(1).split("·")]
            for m in ENTRY_RE.finditer(content or "")]


def entry_segs(header):
    """A '### …' header line → its stripped segments (the _entries split)."""
    return [s.strip() for s in (header or "")[4:].split("·")]


def entry_headers(content):
    """Every entry's FULL header line, in note order - the hub's 💶 Adjust
    amount names no entry, so the verb offers these."""
    return [m.group(0) for m in ENTRY_RE.finditer(content or "")]


def entry_matches(content, date, marker):
    """The FULL header lines of the entries dated `date` wearing `marker`,
    in note order - how a money row names its entry (entry_date +
    entry_marker ride the row's variables into ⌘ Actions, 2026-12-03).
    Usually one; two payments on one day are two, and the caller asks."""
    out = []
    for m in ENTRY_RE.finditer(content or ""):
        segs = [s.strip() for s in m.group(1).split("·")]
        if (segs[0][:10] == (date or "")[:10]
                and (segs[1] if len(segs) > 1 else "") == (marker or "")):
            out.append(m.group(0))
    return out


def header_cut(content, header):
    """The percentage in force for the entry whose FULL header line is
    `header` (as entry_headers / entry_matches return it): its own 🫵
    segment, else the latest stated above it, else the global cut
    (entries_cut; None = the cut is off). The global cut when the line is
    not in the content. 💶 Adjust amount re-stamps the linked task with
    the cut of the new figure at this percentage."""
    for head, (_segs, pct) in zip(entry_headers(content), entries_cut(content)):
        if head == header:
            return pct
    return cut_percent()


def recharge_seg(old, typed):
    """The new charged segment for what he typed over the old one (💶
    Adjust amount, Vex 2026-12-03): a gratis word as typed ('gift'), a
    figure carrying its own symbol as typed ('300€', '$300'), a BARE
    figure dressed in the old segment's symbol on the old side ('450€' +
    '500' → '500€', '$450' + '500' → '$500', a bare old stays bare); a
    minus is a refund. None when it does not read as an amount."""
    s = (typed or "").strip().replace("\u2212", "-")
    if not s:
        return None
    if is_gratis(s):
        return s
    if _num(s) is None:
        return None
    if re.fullmatch(r"-?[\d.,]+", s):
        _v, sym, pre = _amount_of(["", "", "", old or ""])
        if sym:
            return f"{sym}{s}" if pre else f"{s}{sym}"
    return s


def set_entry_charged(content, header, charged):
    """Rewrite the charged (4th) segment of ONE entry - `header` exactly as
    entry_matches returned it - and recompute Paid. Every other segment
    stays (the date, the marker, the duration, a 🫵 percentage); a header
    short of four segments grows the slot. The line is matched WHOLE
    (^…$), so a header that is a prefix of a longer one never touches it.
    (new_content, old_seg), or None when the header is no longer in the
    content (a stale screen)."""
    pat = re.compile(rf"^{re.escape(header or '')}$", re.M)
    if not header or not pat.search(content or ""):
        return None
    segs = entry_segs(header)
    while len(segs) < 4:
        segs.append("-")
    old = segs[3]
    segs[3] = _seg(charged)
    new_head = "### " + " · ".join(segs)
    return _set_paid_line(pat.sub(lambda _m: new_head, content, count=1)), old


GRATIS_RE = re.compile(r"(?i)^(free|gift|gratis|friend|friends|🖤)$")


def is_gratis(seg):
    """A gratis charge segment ('gift', 'free', …): the session is logged and
    counted, but its hours stay OUT of the money-per-hour math (Vex ruling
    2026-07-20 - a friend tattoo must not drag the rate)."""
    return bool(seg and GRATIS_RE.fullmatch(seg.strip()))


# ── 🫵 the percentage (Vex 2026-11-05: "not every shop I work in has the
# same percentage") - an entry may carry its OWN share as a fifth segment,
# "### 2026-10-31 · S1 · 2h · 400 · 🫵 60%"; every reader of the first four
# segments is untouched by it. An entry without one inherits the latest
# stated above it in the logbook (the shop for this tattoo, until it
# changes), and before any the global crm_cut (cut_percent, 50 by default).
CUT_SEG_RE = re.compile(r"^🫵\s*(\d+(?:[.,]\d+)?)\s*%?$")
_NO_DEFAULT = object()


def parse_cut(text):
    """A typed percentage - '60', '60%', '62,5', '🫵 60%' - as a float in
    (0, 100]; None for blank or anything else."""
    s = (text or "").strip().lstrip("🫵").strip().rstrip("%").strip()
    try:
        v = float(s.replace(",", "."))
    except ValueError:
        return None
    return v if 0 < v <= 100 else None


def cut_seg(p):
    """'🫵 60%' - the entry segment that carries the percentage."""
    return f"🫵 {p:g}%"


def entry_cut(segs):
    """The entry's OWN percentage from its '🫵 60%' segment (the fifth on),
    None when it carries none."""
    for seg in segs[4:]:
        m = CUT_SEG_RE.fullmatch((seg or "").strip())
        if m:
            return float(m.group(1).replace(",", "."))
    return None


def entries_cut(content, default=_NO_DEFAULT):
    """[(segs, percent)] in note order, every entry with the percentage in
    force for it: its own 🫵 segment, else the latest one stated above it,
    else `default` (the global cut_percent() when not given; None = the cut
    is off and such an entry has no share)."""
    cur = cut_percent() if default is _NO_DEFAULT else default
    out = []
    for segs in _entries(content):
        own = entry_cut(segs)
        if own is not None:
            cur = own
        out.append((segs, cur))
    return out


def last_cut(content):
    """The percentage in force after the last entry - the next session's
    default - or the global one (None = off)."""
    rows = entries_cut(content)
    return rows[-1][1] if rows else cut_percent()


def share_of(amount, percent):
    """The artist's share of an amount at a percentage; None without
    either."""
    if amount is None or percent is None:
        return None
    return amount * percent / 100.0


def _share_raw(content):
    """Σ the artist's share over a logbook's priced entries, each at ITS
    percentage; None when no entry carries one (the cut is off)."""
    total, any_ = 0.0, False
    for segs, p in entries_cut(content):
        amt, _s, _p = _amount_of(segs)
        sh = share_of(amt, p)
        if sh is not None:
            total += sh
            any_ = True
    return total if any_ else None


def gratis_count(content):
    """How many sessions in this logbook were on the house."""
    n = 0
    for m in ENTRY_RE.finditer(content or ""):
        segs = [s.strip() for s in m.group(1).split("·")]
        if len(segs) > 3 and is_gratis(segs[3]):
            n += 1
    return n


def lifetime_gratis(cust_tid):
    """On-the-house session count across ALL the customer's logbooks."""
    return sum(gratis_count(lb.get("content") or "")
               for lb in customer_logbooks(cust_tid))


def chair_minutes(content):
    """Minutes in the chair over a logbook's entries, gratis sessions OUT
    (the is_gratis ruling: a free tattoo never drags the rate). The
    per-tattoo and per-customer money rows divide by this."""
    mins = 0
    for segs in _entries(content):
        if len(segs) > 3 and is_gratis(segs[3]):
            continue
        if len(segs) > 2:
            mins += dur_minutes(segs[2]) or 0
    return mins


def lifetime_hours(cust_tid):
    """Hours in the chair across ALL the customer's logbooks (gratis out),
    rounded the way sum_entries rounds."""
    mins = sum(chair_minutes(lb.get("content") or "")
               for lb in customer_logbooks(cust_tid))
    return round(mins / 60.0, 1)


def _seg_sym(seg):
    """(sym, is_prefix) of a clean money segment ('$300', '250€',
    '250 EUR' - a SHORT pre/suffix), ('', False) for free text."""
    m = re.fullmatch(r"\s*([^\d\s.,\-]{1,3})?\s*-?[\d.,]+\s*([^\d\s.,\-]{1,3})?\s*",
                     seg or "")
    if m and (m.group(1) or m.group(2)):
        return (m.group(1), True) if m.group(1) else (m.group(2), False)
    return "", False


def _totals_raw(content):
    """(total_float, session_count, sym, sym_is_prefix) - the numeric core.
    Money sums segment 4 of every entry (consultation charges count); the
    count = max(highest S-number, number of S-entries) - sessions are
    numbered, so a single backlog-import entry marked S5 honestly reads
    '5 sessions'. Currency symbol: only a SHORT pre/suffix of a clean number
    segment counts ('$300', '250€', '250 EUR') - free text ('cash maybe 50',
    '250,-') falls back to €, never absorbed into the chip."""
    total, n, top, sym, pre = 0.0, 0, 0, "", False
    for segs in _entries(content):
        m_s = re.fullmatch(r"S(\d+)", (segs[1] if len(segs) > 1 else "") or "")
        if m_s:
            n += 1
            top = max(top, int(m_s.group(1)))
        if len(segs) > 3:
            v = _num(segs[3])
            if v is not None:
                total += v
                if not sym:
                    m = re.fullmatch(
                        r"\s*([^\d\s.,\-]{1,3})?\s*[\d.,]+\s*([^\d\s.,\-]{1,3})?\s*",
                        segs[3])
                    if m and (m.group(1) or m.group(2)):
                        sym, pre = ((m.group(1), True) if m.group(1)
                                    else (m.group(2), False))
    return total, max(n, top), sym, pre


def _fmt_money(total, sym, pre):
    num = f"{int(total)}" if total == int(total) else f"{total:.2f}"
    return f"{sym}{num}" if pre else f"{num}{sym}"


def totals(content):
    """(money_str, session_count) recomputed from the session headers."""
    total, n, sym, pre = _totals_raw(content)
    if total == 0 and n == 0:
        return "-", 0
    return _fmt_money(total, sym or "€", pre), n


def quoted_of(content):
    """(value_float, display_str) from the header 'Quoted:' line, or None."""
    head = (content or "").partition("\n## ")[0]
    m = re.search(r"^Quoted: (.+)$", head, re.M)
    if not m:
        return None
    v = _num(m.group(1))
    return (v, m.group(1).strip()) if v is not None else None


def paid_summary(content):
    """The one Paid display everyone renders: '750€ · 1 session', or with a
    quote: '550€ of 800€ · 250€ open · 3 sessions'. Recomputed always."""
    total, n, sym, pre = _totals_raw(content)
    q = quoted_of(content)
    word = _sessions_word(n)
    if q is None:
        if total == 0 and n == 0:
            return f"- · 0 sessions"
        return f"{_fmt_money(total, sym or '€', pre)} · {n} {word}"
    remaining = q[0] - total
    money = _fmt_money(total, sym or "€", pre) if (total or n) else "-"
    if remaining > 0:
        open_s = _fmt_money(remaining, sym or "€", pre) + " open"
    elif remaining < 0:   # paid past the quote - say so, never 'settled'
        open_s = _fmt_money(-remaining, sym or "€", pre) + " over"
    else:
        open_s = "settled"
    return f"{money} of {q[1]} · {open_s} · {n} {word}"


def _sessions_word(n):
    return "session" if n == 1 else "sessions"


def _set_paid_line(content):
    """Rewrite (or insert) the header 'Paid: …' line from the entries.
    Scoped to the HEADER region (before the first '## ') so a body line that
    happens to start with 'Paid:' is never clobbered; lambda replacement so
    user text (currency residue, backslashes) is never a regex template."""
    line = f"Paid: {paid_summary(content)}"
    head, sep, tail = (content or "").partition("\n## ")
    if re.search(r"^Paid: .*$", head, re.M):
        head = re.sub(r"^Paid: .*$", lambda _m: line, head, count=1, flags=re.M)
    else:
        hl = head.split("\n")
        head = "\n".join(hl[:1] + [line] + hl[1:])
    return head + sep + tail


def purge_cache(tid, pid=None):
    """Drop a deleted task from every cache pool (the 🗑 delete road,
    2026-07-27) - the pickers must not resurrect it before the sync.
    pid: ALSO invalidate that project's browse cache - the CRM calendar's
    project_data_ ghosted cascade-deleted session rows until the hourly
    sync (review find 2026-07-28; delete_action.py had the pattern)."""
    try:
        for key in ("all_notes", "all_tasks", "completed_tasks"):
            pool = [t for t in (cache_store.get(key) or [])
                    if t.get("id") != tid]
            cache_store.set(key, pool)
        for rp in areas.records_pids():
            cache_store.invalidate(f"project_data_{rp}")
        if pid and pid not in areas.records_pids():
            cache_store.invalidate(f"project_data_{pid}")
    except Exception:
        cache_store.invalidate()


def logbook_notes(include_archived=True):
    """THE logbook pool: 🎨 active (+ 🏛️ archived) notes in records
    order, deduped, person-shaped notes excluded (a crmcold lead
    carries bare ARCHIVE_TAG and is NOT a logbook). Every
    logbook-listing surface rides this ONE pool (Vex simplification
    green 2026-07-26) - the cold-lead leak dies everywhere at once."""
    out, seen = [], set()
    tags = ([areas.LOGBOOK_TAG, areas.ARCHIVE_TAG] if include_archived
            else [areas.LOGBOOK_TAG])
    for tag in tags:
        for lb in records_notes(tag):
            if lb["id"] in seen or PERSON_RE.match(lb.get("title") or ""):
                continue
            seen.add(lb["id"])
            out.append(lb)
    return out


def logbook_archived(lb):
    """Archived? - from the note's own tags (the LIST it sits in is a
    consequence, never the oracle: a note Vex drags by hand keeps its
    state through its tags)."""
    return areas.ARCHIVE_TAG in {str(t).lower()
                                 for t in (lb.get("tags") or [])}


def logbook_base(lb):
    """'{Customer} - {tattoo}' Eagle-facing base name from a logbook
    title '🎨 C • T' (archived '🏛️' too). His Eagle folders use ' - '."""
    t = re.sub(r"^[🎨🏛️\s]+", "", (lb.get("title") or "").strip())
    parts = [s.strip() for s in t.split("•") if s.strip()]
    return " - ".join(parts) if parts else t


def content_dest_of(content):
    """Header 🎬 line → 'tv' | 'fm' | 'studio' | '-' (explicit ➖) |
    '' (never set)."""
    head = (content or "").partition("\n## ")[0]
    m = re.search(r"^🎬 (TV|FM|STUDIO|➖)$", head, re.M)
    return {"TV": "tv", "FM": "fm", "STUDIO": "studio",
            "➖": "-"}[m.group(1)] if m else ""


def _set_header_line(content, emoji, line):
    """Rewrite (or append) a '{emoji} …' line in the HEADER region -
    same scoping discipline as _set_paid_line, lambda replacement so
    values are never regex templates."""
    head, sep, tail = (content or "").partition("\n## ")
    pat = rf"^{emoji} .*$"
    if re.search(pat, head, re.M):
        head = re.sub(pat, lambda _m: line, head, count=1, flags=re.M)
    else:
        head = head.rstrip("\n") + f"\n{line}\n"
    return head + sep + tail


def set_content_dest(content, dest):
    """Write the header '🎬 TV|FM|STUDIO|➖' line (dest 'tv'/'fm'/
    'studio'/'-')."""
    label = {"tv": "TV", "fm": "FM", "studio": "STUDIO", "-": "➖"}[dest]
    return _set_header_line(content, "🎬", f"🎬 {label}")


def eagle_folder_of(content):
    """Header 🦅 line → (folder_id, lib_key) - ('', '') when absent.
    Line shape: '🦅 [Eagle folder](eagle://folder/<id>) · CRM' -
    TickTick only linkifies the markdown scheme (Vex smoke 2026-07-26);
    the plain pre-markdown form stays parseable. Clicking works only
    while that library is open - eagle:// cannot switch (probed: no
    URL form does); the Alfred rows switch first."""
    head = (content or "").partition("\n## ")[0]
    m = re.search(r"^🦅 (?:\[[^\]]*\]\()?eagle://folder/([^)\s]+)\)?"
                  r" · (\w+)$", head, re.M)
    return (m.group(1), m.group(2).lower()) if m else ("", "")


def set_eagle_folder(content, fid, lib="crm"):
    return _set_header_line(
        content, "🦅",
        f"🦅 [Eagle folder](eagle://folder/{fid}) · {lib.upper()}")


def next_snum(log_content, log_tid, include_tasks=True):
    """Next session number: max(S in logged entries, S in OPEN calendar tasks
    linking this logbook) + 1 - so a scheduled-but-not-yet-done S1 makes the
    next one S2, and entry-less fresh logbooks start at S1.
    include_tasks=False = entries only - LOGGING history (past sessions) must
    not be renumbered by a task that's merely scheduled (the Bruno case: open
    S1 task pushed the first past-session offer to S2)."""
    top = 0
    for segs in _entries(log_content):
        if len(segs) > 1:
            m = re.fullmatch(r"S(\d+)", segs[1] or "")
            if m:
                top = max(top, int(m.group(1)))
    if not include_tasks:
        return top + 1
    for t in cache_store.get("all_tasks") or []:
        if ((t.get("_projectId") or t.get("projectId")) == areas.CRM_ID
                and t.get("status", 0) == 0
                and f"/tasks/{log_tid})" in (t.get("title") or "")):
            sn = title_snum(t.get("title") or "")
            if sn:
                top = max(top, sn)
    return top + 1


def current_snum(log_content, log_tid):
    """The session being WORKED (photo naming/tagging): max(S in logged
    entries, S of open linked tasks already STARTED - local start date
    today or earlier). A session that has NOT started must never
    renumber today's shots. Two ways it can be un-started, and BOTH are
    excluded:
      - dated in the FUTURE (review find 2026-07-25 - sibling of the
        Bruno case in next_snum's docstring)
      - DATELESS, i.e. dormant (Vex smoke 2026-07-28: Luca • Pharaoph
        had S1+S2 logged and an open UNDATED S3 reserved, so 'attach to
        this session' filed the shots as S3 when S2 was the session he
        had just done). A dateless CRM task is dormant BY DEFINITION -
        it has no start date, so it cannot be "already started", and
        📅 Schedule exists precisely to give it one.
    Min 1, so a fresh logbook whose only S1 task is still dormant still
    imports as S1. next_snum deliberately keeps counting dormant tasks:
    for SCHEDULING the next session you must skip past a reserved S3,
    which is the opposite question."""
    top = 0
    for segs in _entries(log_content):
        if len(segs) > 1:
            m = re.fullmatch(r"S(\d+)", segs[1] or "")
            if m:
                top = max(top, int(m.group(1)))
    today = _today()
    for t in cache_store.get("all_tasks") or []:
        if ((t.get("_projectId") or t.get("projectId")) != areas.CRM_ID
                or t.get("status", 0) != 0
                or f"/tasks/{log_tid})" not in (t.get("title") or "")):
            continue
        due = t.get("startDate") or t.get("dueDate") or ""
        if not due:
            continue                       # dormant = never started
        try:
            from filtering import utc_str_to_local_date
            day = utc_str_to_local_date(due)
        except Exception:
            day = due[:10]
        if day > today:
            continue
        sn = title_snum(t.get("title") or "")
        if sn:
            top = max(top, sn)
    return max(1, top)


# ── note builders / writers ──────────────────────────────────────────────────

def _seg(v):
    v = (v or "").strip()
    return v if v else "-"


def create_customer(name, phone="", mail="", bday="", insta="", tag=None):
    """New person note in the records list: 👤 customer, or 🎣 lead when
    tag=areas.LEAD_TAG (same note shape, different marker + kanban group;
    convert_lead swaps 🎣 → 👤). Returns the created task."""
    tag = tag or areas.CUSTOMER_TAG
    insta = ("@" + insta.lstrip("@")) if (insta or "").strip() else ""
    content = (f"📞 {_seg(phone)} · ✉️ {_seg(mail)} · 🎂 {_seg(bday)}"
               f" · 📸 {_seg(insta)}\n\n"
               "## Fun facts\n\n## Tattoos\n\n## Notes\n")
    _ensure_tag(tag)
    mark = "🎣" if tag == areas.LEAD_TAG else "👤"
    t = _api().create_task(title=f"{mark} {_safe_name(name)}",
                           project_id=areas.RECORDS_ID, content=content,
                           tags=[tag], kind="NOTE")
    _inject_cache(t)
    return t


CONSULT_PREP_FILE = os.path.expanduser("~/.ticktick_alfred/consult_prep.txt")
CONSULT_PREP_DEFAULT = """- Placement:
- Size:
- Style / references:
- Budget:
- Timeline / availability:
- Health notes (allergies, skin, meds):"""


def _consult_prep_lines():
    """The consult question sheet - user-editable file, default on first use."""
    try:
        with open(CONSULT_PREP_FILE) as f:
            return f.read().strip()
    except OSError:
        try:
            with open(CONSULT_PREP_FILE, "w") as f:
                f.write(CONSULT_PREP_DEFAULT)
        except OSError:
            pass
        return CONSULT_PREP_DEFAULT


def create_logbook(cust, tattoo, started=None, quoted="", prep=False,
                   project_id=None, eagle_line=""):
    """New 🎨 logbook note for a customer + its bullet in the customer note.
    started overrides the Started date (backlog imports); quoted adds the
    'Quoted:' header line the Paid math renders progress against.
    project_id births the note in a NON-Records list (the year lists -
    Vex's one-write-instead-of-two refinement, gated on probe P0
    2026-07-31: a kind=NOTE task born in a TASK-kind list keeps
    kind/body/tags). eagle_line plants the 🦅 folder link AT CREATE so
    the migration engine never spends a get+update pair on it.
    started: an ISO day, None = today, '-' = UNKNOWN (the album verbs,
    2026-09-11: a tattoo whose shots carry no capture date) - the
    header reads 'Started -' like the migration's undated logbooks,
    and archive_year then falls back to the finish day."""
    started = (str(started).strip() if started else "") or _today()
    cust_pid = cust.get("_projectId") or cust.get("projectId") or areas.RECORDS_ID
    title = f"🎨 {_safe_name(customer_display(cust))} • {_safe_name(tattoo)}"
    q_line = f"Quoted: {quoted.strip()}\n" if (quoted or "").strip() else ""
    prep_block = ""
    if prep:
        prep_block = "## Consult prep\n" + _consult_prep_lines() + "\n\n"
    e_line = f"{eagle_line.rstrip()}\n" if (eagle_line or "").strip() else ""
    content = (f"👤 {task_link(cust_pid, cust['id'], (cust.get('title') or '').strip())}"
               f" · Started {started} · Finished -\n"
               f"Paid: - · 0 sessions\n{q_line}{e_line}\n"
               f"{prep_block}## Sessions\n\n## Notes\n")
    _ensure_tag(areas.LOGBOOK_TAG)
    t = _api().create_task(title=title,
                           project_id=project_id or areas.RECORDS_ID,
                           content=content, tags=[areas.LOGBOOK_TAG], kind="NOTE")
    _inject_cache(t)
    sync_customer_bullet({**t, "content": content})
    return t


def ensure_archive_list(year=None):
    """pid of THE archive list (📦CRM Archive), minting it beside Records
    on first need and appending to the projects cache IN PLACE
    (invalidate('projects') broke search once - never again). `year` is
    accepted for the migration engine's call shape and ignored: the year
    is a TAG now, not a list."""
    aid = areas.archive_id()
    if aid:
        return aid
    # cache miss: verify LIVE before minting - a kill between a landed
    # create and the cache append would otherwise mint a twin list
    try:
        live = _api().get_projects()
        for p in live or []:
            if "crm archive" in (p.get("name") or "").casefold():
                pool = list(cache_store.get("projects") or [])
                if not any(x.get("id") == p.get("id") for x in pool):
                    pool.append(p)
                    cache_store.set("projects", pool)
                return p.get("id")
    except Exception:
        pass
    group = (areas._project(areas.RECORDS_ID) or {}).get("groupId")
    p = _api().create_project(areas.ARCHIVE_LIST_NAME, group_id=group)
    pool = list(cache_store.get("projects") or [])
    pool.append(p)
    cache_store.set("projects", pool)
    return p.get("id")


def ensure_year_tag(year):
    """The 📦crm<year> tag exists, nested under the archive parent tag."""
    tag = areas.year_tag(year)
    _ensure_tag(areas.ARCHIVE_PARENT_TAG)
    _ensure_tag(areas.year_tag_label(year), parent=areas.ARCHIVE_PARENT_TAG)
    return tag


def started_year(content):
    """The Started year from a logbook header ('' when unknown)."""
    m = re.search(r"Started (\d{4})-\d\d-\d\d", content or "")
    return m.group(1) if m else ""


def archive_year(content, when=None):
    """THE year rule (Vex 2026-09-09, the year lists keyed the same way):
    the year the tattoo STARTED; a backlog finish date or today when the
    header carries no date; '' = unknown (no year tag)."""
    y = started_year(content)
    if y:
        return y
    m = re.match(r"(\d{4})", when or "")
    return m.group(1) if m else ""


def note_year(note):
    """A note's archive year: its year tag first, else the Started year."""
    return (areas.year_of_tags(note.get("tags") or [])
            or started_year(note.get("content") or ""))


def _year_tags_stripped(tags):
    return [t for t in (tags or []) if not areas.is_year_tag(t)]


def archive_note(tid, year="", live=None, drop=()):
    """THE archive road: ARCHIVE_TAG on (state), the year tag on when a
    year is known (kanban column), the note MOVED into the archive list.
    `drop` = extra tags to shed (a cold lead loses lead/customer).
    Returns the pid it lives in now. Idempotent - a note already there
    only gets its tags aligned."""
    if live is None:
        live = get_note(tid)
    pid = live.get("projectId") or pid_of(live)
    dest = ensure_archive_list()
    shed = {areas.ARCHIVE_TAG, *(str(t).lower() for t in drop)}
    tags = [t for t in _year_tags_stripped(live.get("tags") or [])
            if str(t).lower() not in shed]
    tags.append(areas.ARCHIVE_TAG)
    _ensure_tag(areas.ARCHIVE_TAG)
    if year:
        tags.append(ensure_year_tag(year))
    api = _api()
    if [str(t).lower() for t in tags] != \
            [str(t).lower() for t in (live.get("tags") or [])]:
        api.update_task(tid, pid, current=live, tags=tags)
        live = {**live, "tags": tags}
        _patch_cache(tid, tags=tags)
    if dest and pid != dest:
        api.move_task(tid, pid, dest)
        _move_cache(tid, dest)
        pid = dest
    return pid


def unarchive_note(tid, live=None):
    """Back to Records: year tag off, the note moved home. The caller
    owns the state tags (reopen_logbook swaps archive → logbook)."""
    if live is None:
        live = get_note(tid)
    pid = live.get("projectId") or pid_of(live)
    tags = _year_tags_stripped(live.get("tags") or [])
    api = _api()
    if len(tags) != len(live.get("tags") or []):
        api.update_task(tid, pid, current=live, tags=tags)
        live = {**live, "tags": tags}
        _patch_cache(tid, tags=tags)
    if pid != areas.RECORDS_ID:
        api.move_task(tid, pid, areas.RECORDS_ID)
        _move_cache(tid, areas.RECORDS_ID)
        pid = areas.RECORDS_ID
    return pid


def set_year(tid, year, live=None):
    """Retag an archived note's year (the workflow's answer to the kanban
    drag). Returns the tag written."""
    if live is None:
        live = get_note(tid)
    pid = live.get("projectId") or pid_of(live)
    tags = _year_tags_stripped(live.get("tags") or [])
    tag = ensure_year_tag(year)
    tags.append(tag)
    _api().update_task(tid, pid, current=live, tags=tags)
    _patch_cache(tid, tags=tags)
    return tag


def _bullet_for(logbook):
    """The customer note's ## Tattoos line, rebuilt from logbook truth."""
    content = logbook.get("content") or ""
    pid = logbook.get("_projectId") or logbook.get("projectId") or areas.RECORDS_ID
    started  = (re.search(r"Started (\S+)", content) or [None, "-"])[1]
    finished = (re.search(r"Finished (\S+)", content) or [None, "-"])[1]
    link = task_link(pid, logbook["id"], logbook.get("title") or "")
    return (f"- {link} - started {started} · finished {finished}"
            f" · {paid_summary(content)}")


def sync_customer_bullet(logbook):
    """Rebuild this logbook's bullet inside its customer's ## Tattoos list
    (replace-by-link-match; hand-deleted bullet → re-appended)."""
    hit = parse_first_link(logbook.get("content") or "")
    if not hit:
        return
    _, cust_pid, cust_tid = hit
    api = _api()
    cust = api.get_task(cust_pid, cust_tid)
    content = cust.get("content") or ""
    bullet = _bullet_for(logbook)
    needle = f"/tasks/{logbook['id']})"
    lines = content.split("\n")
    replaced = False
    for i, l in enumerate(lines):
        if needle in l and l.lstrip().startswith("-"):
            lines[i] = bullet
            replaced = True
            break
    new = "\n".join(lines) if replaced \
        else _append_under(content, "## Tattoos", bullet, blank=False)
    api.update_task(cust_tid, cust_pid, current=cust, content=new)
    _patch_cache(cust_tid, content=new)


def drop_customer_bullet(logbook):
    """Inverse of sync_customer_bullet, for the 🗑 delete road: the dead
    logbook's bullet leaves its customer's ## Tattoos list (a deleted
    note would otherwise keep a corpse link forever). Best-effort."""
    hit = parse_first_link(logbook.get("content") or "")
    if not hit:
        return
    _, cust_pid, cust_tid = hit
    try:
        api = _api()
        cust = api.get_task(cust_pid, cust_tid)
        content = cust.get("content") or ""
        needle = f"/tasks/{logbook['id']})"
        lines = [l for l in content.split("\n")
                 if not (needle in l and l.lstrip().startswith("-"))]
        new = "\n".join(lines)
        if new != content:
            api.update_task(cust_tid, cust_pid, current=cust, content=new)
            _patch_cache(cust_tid, content=new)
    except Exception:
        pass


def _fresher_content(log_tid, live_content):
    """Stale-read guard: TickTick reads can lag a just-written update (burst
    imports LOST two logbooks' entries this way, 2026-07-20). The cache is
    patched after every successful write - when the cached copy holds MORE
    session entries than the live read, the cache is the fresher truth."""
    for key in ("all_notes", "all_tasks"):
        for c in cache_store.get(key) or []:
            if c.get("id") == log_tid:
                cc = c.get("content") or ""
                if cc.count("### ") > (live_content or "").count("### "):
                    return cc
                return live_content
    return live_content


def append_session(log_pid, log_tid, marker, duration="", charged="", text="",
                   when=None, cut=None):
    """Log one entry: append under ## Sessions, recompute Paid, sync the
    customer bullet. marker = 'S<n>' or 'consultation'. `cut` = the
    artist's percentage for THIS entry (the 🫵 fifth segment, 2026-11-05);
    None = the entry inherits the logbook's (entries_cut).
    Returns (updated_content, money_str, session_count, live_logbook_title) -
    the title is the CURRENT one (a rename must not leave the S<n+1> prefill
    holding the stale link text frozen in the completed task's title)."""
    api = _api()
    lb, log_pid = locate(log_tid, log_pid)   # live - dialogs are slow, cache lags
    day = when or _today()
    entry = f"### {day} · {marker} · {_seg(duration)} · {_seg(charged)}"
    if cut is not None:
        entry += f" · {cut_seg(cut)}"
    if (text or "").strip():
        entry += f"\n{text.strip()}"
    base = _fresher_content(log_tid, lb.get("content") or "")
    content = _append_under(base, "## Sessions", entry)
    content = _set_paid_line(content)
    # Backdated entry BEFORE the Started date → the Started stamp was wrong
    # (adopted mid-project logbooks get created "today"): pull it back.
    ms = re.search(r"Started (\d{4}-\d{2}-\d{2})", content)
    if ms and day < ms.group(1):
        content = content[:ms.start(1)] + day + content[ms.end(1):]
    api.update_task(log_tid, log_pid, current=lb, content=content)
    # Mirror the LIVE title too: the S<n+1> prefill's [[title]] resolves
    # against the cache - an app-side rename otherwise leaves it literal.
    fields = {"content": content}
    if lb.get("title"):
        fields["title"] = lb["title"]
    _patch_cache(log_tid, **fields)
    sync_customer_bullet({**lb, "content": content})
    money, n = totals(content)
    return content, money, n, (lb.get("title") or "")


def replace_sessions(log_pid, log_tid, body, started=None, finished=None):
    """Rewrite a logbook's WHOLE ## Sessions section in ONE write: the 🕰
    re-backfill (Vex 2026-11-05: "I need to be able to adjust the entry
    more than once") replaces the month's entries instead of appending a
    second set (money would double). Paid recomputed, the Started /
    Finished stamps rewritten when given, the customer bullet synced.
    Returns (content, money_str, session_count)."""
    api = _api()
    lb, log_pid = locate(log_tid, log_pid)
    content = _set_section(_fresher_content(log_tid, lb.get("content") or ""),
                           "## Sessions", body)
    content = _set_paid_line(content)
    for word, day in (("Started", started), ("Finished", finished)):
        if day:
            content = re.sub(rf"{word} \S+", f"{word} {day}", content, count=1)
    api.update_task(log_tid, log_pid, current=lb, content=content)
    _patch_cache(log_tid, content=content)
    sync_customer_bullet({**lb, "content": content})
    money, n = totals(content)
    return content, money, n


def _plant_image_ref(content, heading, occurrence, ref):
    """Insert `ref` at the END of one session block - the block whose ###
    heading line equals `heading` (occurrence-th match; non-S markers like
    no-show can repeat). Pure text-in text-out."""
    lines = (content or "").split("\n")
    hits = [i for i, l in enumerate(lines) if l.strip() == heading.strip()]
    if not hits or occurrence >= len(hits):
        raise ValueError(f"heading not found: {heading}")
    start = hits[occurrence]
    end = len(lines)
    for j in range(start + 1, len(lines)):
        s = lines[j].lstrip()
        if s.startswith("### ") or s.startswith("## "):
            end = j
            break
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1   # hug the entry text, keep the blank gap after the block
    lines.insert(end, ref)
    return "\n".join(lines)


def insert_session_image(log_pid, log_tid, heading, occurrence, ref):
    """Plant an ![image](attid/fname) line under one session heading. The
    attachment must already be uploaded to the note or the ref renders
    broken. Returns updated content."""
    return insert_session_images(log_pid, log_tid,
                                 [(heading, occurrence, ref)])


def insert_session_images(log_pid, log_tid, items):
    """Batch plant: [(heading, occurrence, ref)] in ONE read + ONE write -
    a Finder-roll's worth of photos must not burn a rate-limit window.
    Occurrences stay stable across inserts (refs never add ### lines)."""
    api = _api()
    lb, log_pid = locate(log_tid, log_pid)
    content = lb.get("content") or ""
    for heading, occurrence, ref in items:
        content = _plant_image_ref(content, heading, occurrence, ref)
    api.update_task(log_tid, log_pid, current=lb, content=content)
    _patch_cache(log_tid, content=content)
    return content


def finish_logbook(log_pid, log_tid, when=None):
    """Stamp Finished, retag logbook → archive, retitle 🎨 → 🏛️ (Vex ruling
    2026-07-20: the archive wears its own emoji), sync the customer bullet.
    when = ISO date for backlog imports (the last session's day); None = today."""
    api = _api()
    lb, log_pid = locate(log_tid, log_pid)
    content = re.sub(r"Finished \S+", f"Finished {when or _today()}",
                     _fresher_content(log_tid, lb.get("content") or ""), count=1)
    _ensure_tag(areas.ARCHIVE_TAG)
    tags = [t for t in (lb.get("tags") or [])
            if str(t).lower() not in (areas.LOGBOOK_TAG, areas.ARCHIVE_TAG)] \
        + [areas.ARCHIVE_TAG]
    title = lb.get("title") or ""
    fields = {"content": content, "tags": tags}
    if title.startswith("🎨 "):
        fields["title"] = "🏛️ " + title[len("🎨 "):]
    api.update_task(log_tid, log_pid, current=lb, **fields)
    _patch_cache(log_tid, **fields)
    # the move: year tag + the ONE archive list (Vex 2026-09-09)
    year = archive_year(content, when)
    new_pid = archive_note(log_tid, year, live={**lb, **fields,
                                                "projectId": log_pid})
    if "title" in fields:
        _ripple_task_link_text(log_tid, fields["title"])
    sync_customer_bullet({**lb, "content": content,
                          "title": fields.get("title") or title,
                          "projectId": new_pid, "_projectId": new_pid})
    return new_pid


def append_note_line(pid, tid, text, section="## Notes", stamp=True):
    """Free-text line under a section (## Notes timestamped by default;
    ## Fun facts takes bare bullets - facts don't age)."""
    api = _api()
    note, pid = locate(tid, pid)
    if stamp:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        line = f"- {ts} - {text.strip()}"
    else:
        line = f"- {text.strip()}"
    content = _append_under(note.get("content") or "", section, line,
                            blank=False)
    api.update_task(tid, pid, current=note, content=content)
    _patch_cache(tid, content=content)
    return content


# ── merge two logbooks (ALBUMS 2026-09-11: 🔗 Merge album into this) ────────
# Pure core + live wrapper, kept apart like every other writer here: the
# content merge is unit-tested over fixture notes, the wrapper is the only
# place TickTick is touched.

def _split_sections(content):
    """(header, [(heading, body_lines)]) - the header is the text before
    the first '## ' line, sections keep their order."""
    lines = (content or "").split("\n")
    idx = [i for i, l in enumerate(lines) if l.startswith("## ")]
    if not idx:
        return "\n".join(lines), []
    header = "\n".join(lines[:idx[0]])
    secs = []
    for j, i in enumerate(idx):
        end = idx[j + 1] if j + 1 < len(idx) else len(lines)
        secs.append((lines[i].strip(), lines[i + 1:end]))
    return header, secs


def _trim(lines):
    """Body lines without leading/trailing blanks."""
    out = list(lines or [])
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def _session_blocks(body):
    """(preamble_lines, [block_lines]) of a ## Sessions body: a block is
    one '### …' heading plus everything under it (image refs and text
    travel with their session)."""
    pre, blocks, cur = [], [], None
    for l in body or []:
        if l.startswith("### "):
            if cur is not None:
                blocks.append(_trim(cur))
            cur = [l]
        elif cur is None:
            pre.append(l)
        else:
            cur.append(l)
    if cur is not None:
        blocks.append(_trim(cur))
    return _trim(pre), [b for b in blocks if b]


def _block_day(block):
    m = re.match(r"^### (\d{4}-\d{2}-\d{2})", block[0] if block else "")
    return m.group(1) if m else "9999-99-99"


def merge_logbook_content(a_content, b_content, stamp=""):
    """PURE: logbook B folded into logbook A. Sessions appended in date
    order (A's first on a tie, markers untouched, image refs inside their
    blocks carried), ## Notes lines carried (+ `stamp` appended when
    given), every other '## ' section of B carried into A's same-named
    section or inserted before ## Notes, Started = the earlier date,
    Finished = the later date when BOTH are finished else '-', Quoted
    kept from A (B's adopted only when A has none), 🦅 / 🎬 / 👤 header
    lines A's, Paid recomputed."""
    a_head, a_secs = _split_sections(a_content)
    b_head, b_secs = _split_sections(b_content)
    a_map = {h: list(b) for h, b in a_secs}
    b_map = {h: list(b) for h, b in b_secs}
    order = [h for h, _b in a_secs]
    if "## Sessions" not in a_map:
        order.insert(0, "## Sessions")
        a_map["## Sessions"] = []
    if "## Notes" not in a_map:
        order.append("## Notes")
        a_map["## Notes"] = []
    # sessions: both preambles, then every block by date
    a_pre, a_blocks = _session_blocks(a_map["## Sessions"])
    b_pre, b_blocks = _session_blocks(b_map.get("## Sessions", []))
    blocks = sorted(a_blocks + b_blocks, key=_block_day)   # stable: A first
    sess = []
    pre = a_pre + [l for l in b_pre if l.strip()]
    if pre:
        sess += pre
        if blocks:
            sess.append("")
    for i, blk in enumerate(blocks):
        sess += blk
        if i + 1 < len(blocks):
            sess.append("")
    a_map["## Sessions"] = sess
    # notes: A's lines, then B's, then the stamp
    notes = _trim(a_map["## Notes"])
    notes += [l for l in _trim(b_map.get("## Notes", [])) if l.strip()]
    if (stamp or "").strip():
        notes.append(stamp.strip())
    a_map["## Notes"] = notes
    # other sections of B: into A's same-named one, else before ## Notes
    for h, body in b_secs:
        if h in ("## Sessions", "## Notes"):
            continue
        extra = [l for l in _trim(body) if l.strip()]
        if not extra:
            continue
        if h in a_map:
            a_map[h] = _trim(a_map[h]) + extra
        else:
            order.insert(order.index("## Notes"), h)
            a_map[h] = extra
    # header: dates + quote
    head = a_head
    a_st = re.search(r"Started (\d{4}-\d{2}-\d{2})", a_head)
    b_st = re.search(r"Started (\d{4}-\d{2}-\d{2})", b_head)
    starts = [m.group(1) for m in (a_st, b_st) if m]
    if starts:
        head = re.sub(r"Started \S+", lambda _m: f"Started {min(starts)}",
                      head, count=1)
    a_fi = re.search(r"Finished (\d{4}-\d{2}-\d{2})", a_head)
    b_fi = re.search(r"Finished (\d{4}-\d{2}-\d{2})", b_head)
    fin = max(a_fi.group(1), b_fi.group(1)) if (a_fi and b_fi) else "-"
    head = re.sub(r"Finished \S+", lambda _m: f"Finished {fin}", head, count=1)
    if not re.search(r"^Quoted: .+$", head, re.M):
        bq = re.search(r"^Quoted: .+$", b_head, re.M)
        if bq:
            hl = head.split("\n")
            at = next((i + 1 for i, l in enumerate(hl)
                       if l.startswith("Paid: ")), 1)
            hl.insert(at, bq.group(0))
            head = "\n".join(hl)
    # render: header, then each section as 'heading / blank / body / blank'
    out = [head.rstrip("\n"), ""]
    for h in order:
        body = _trim(a_map.get(h, []))
        out.append(h)
        out.append("")
        if body:
            out += body
            out.append("")
    merged = "\n".join(out).rstrip("\n") + "\n"
    return _set_paid_line(merged)


def _swap_customer_link(content, new_link):
    """The header's 👤 link (the FIRST task link) → new_link."""
    m = LINK_RE.search(content or "")
    if not m:
        return content
    return content[:m.start()] + new_link + content[m.end():]


def _customer_bullets_rmw(cust_pid, cust_tid, drop=(), sync=None):
    """ONE read-modify-write of a customer note's ## Tattoos list: the
    bullets of every logbook in `drop` leave, `sync`'s bullet is rebuilt
    (replace-by-link-match, appended when missing). A verb that both
    drops and syncs on the same person posts ONCE - two back-to-back
    GET+POST pairs on one note let a lagging read resurrect the dropped
    line (review 2026-09-11). Drop-only is best-effort like
    drop_customer_bullet; a sync failure raises like sync_customer_bullet."""
    api = _api()
    try:
        cust = api.get_task(cust_pid, cust_tid)
    except Exception:
        if sync is None:
            return
        raise
    content = cust.get("content") or ""
    lines = content.split("\n")
    needles = [f"/tasks/{t})" for t in drop if t]
    if needles:
        lines = [l for l in lines
                 if not (l.lstrip().startswith("-")
                         and any(n in l for n in needles))]
    new = "\n".join(lines)
    if sync is not None:
        bullet = _bullet_for(sync)
        needle = f"/tasks/{sync['id']})"
        out, replaced = [], False
        for l in lines:
            if not replaced and needle in l and l.lstrip().startswith("-"):
                out.append(bullet)
                replaced = True
            else:
                out.append(l)
        new = "\n".join(out) if replaced \
            else _append_under("\n".join(out), "## Tattoos", bullet, blank=False)
    if new == content:
        return
    try:
        api.update_task(cust_tid, cust_pid, current=cust, content=new)
        _patch_cache(cust_tid, content=new)
    except Exception:
        if sync is None:
            return
        raise


def merge_logbooks(a_tid, b_tid, keep_customer=None, title=None):
    """LIVE: fold logbook B into A and retire B (ALBUMS §5 albmergeinto).
    keep_customer: None / 'a' / A's customer tid = A's customer keeps the
    tattoo; 'b' / B's customer tid = B's customer takes it (A's header
    link rewritten, A's old bullet dropped). title: A's FINAL title
    (the verb knows the name it settled on) - rides the same write, its
    🎨/🏛️ marker aligned to A's state. Order: an archived A absorbing an
    active B is reopened FIRST (reopen_logbook returns the state it
    wrote - no re-read between writes), then ONE update of A under ITS
    list (projectId explicit - HANDOFF trap 16): content + the year tag
    when both are archived (the merged Started decides, HANDOFF_CRM §10)
    + the title; every customer note touched ONCE (drop + sync in one
    RMW); B → TickTick Trash (delete_task, restorable) + cache purge.
    Returns {"pid", "content", "customer", "reopened", "live" (A as
    written - the carried state for every later write), "prior"
    ({content, title, tags} of A before), "b_prior" ({content, title,
    tags, pid} of B)}."""
    if not a_tid or not b_tid or a_tid == b_tid:
        raise ValueError("merge needs two different logbooks")
    api = _api()
    a = get_note(a_tid)
    b = get_note(b_tid)
    a_pid = a.get("projectId") or pid_of(a)
    b_pid = b.get("projectId") or pid_of(b)
    a_c = _fresher_content(a_tid, a.get("content") or "")
    b_c = _fresher_content(b_tid, b.get("content") or "")
    prior = {"content": a_c, "title": a.get("title") or "",
             "tags": list(a.get("tags") or [])}
    b_prior = {"content": b_c, "title": b.get("title") or "",
               "tags": list(b.get("tags") or []), "pid": b_pid}
    reopened = False
    if logbook_archived(a) and not logbook_archived(b):
        try:
            back = reopen_logbook(a_pid, a_tid)
            reopened = True
            if isinstance(back, dict):
                a = back
                a_pid = a.get("projectId") or a_pid
                a_c = a.get("content") or a_c
        except Exception:
            pass
    a_cust = parse_first_link(a_c)
    b_cust = parse_first_link(b_c)
    stamp = (f"- {_today()} - merged {(b.get('title') or b_tid).strip()}"
             " into this logbook")
    merged = merge_logbook_content(a_c, b_c, stamp=stamp)
    want_b = bool(b_cust) and (
        keep_customer == "b" or (keep_customer not in (None, "", "a")
                                 and keep_customer == b_cust[2]))
    swapped = bool(want_b and (not a_cust or a_cust[2] != b_cust[2]))
    if swapped:
        merged = _swap_customer_link(
            merged, task_link(b_cust[1], b_cust[2], b_cust[0]))
    fields = {"content": merged}
    if logbook_archived(a) and logbook_archived(b):
        y = archive_year(merged)
        if y and y != areas.year_of_tags(a.get("tags") or []):
            fields["tags"] = _year_tags_stripped(a.get("tags") or []) \
                + [ensure_year_tag(y)]
    if title:
        marker = "🏛️" if logbook_archived(a) else "🎨"
        title = f"{marker} " + re.sub(r"^(?:🎨|🏛️)\s*", "", title.strip())
        if title != (a.get("title") or ""):
            fields["title"] = title
    api.update_task(a_tid, a_pid, current=a, projectId=a_pid, **fields)
    _patch_cache(a_tid, **fields)
    live_a = {**a, **fields, "projectId": a_pid, "_projectId": a_pid}
    if "title" in fields:
        _ripple_task_link_text(a_tid, fields["title"])
    # customer notes: one RMW per person (drop + sync together)
    final = parse_first_link(merged)
    edits = {}
    if swapped and a_cust:
        edits.setdefault(a_cust[2], {"pid": a_cust[1], "drop": set(),
                                     "sync": None})["drop"].add(a_tid)
    if b_cust:
        edits.setdefault(b_cust[2], {"pid": b_cust[1], "drop": set(),
                                     "sync": None})["drop"].add(b_tid)
    if final:
        edits.setdefault(final[2], {"pid": final[1], "drop": set(),
                                    "sync": None})["sync"] = live_a
    for cust_tid, e in edits.items():
        _customer_bullets_rmw(e["pid"], cust_tid, drop=e["drop"],
                              sync=e["sync"])
    api.delete_task(b_pid, b_tid)
    purge_cache(b_tid, b_pid)
    return {"pid": a_pid, "content": merged,
            "customer": final[2] if final else "", "reopened": reopened,
            "live": live_a, "prior": prior, "b_prior": b_prior}
