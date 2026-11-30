#!/usr/bin/env python3
"""🕰 Backfill a month: src/money_backfill.py (the note parser and the entry
plan), the xact.moneybackfill verb (dialogs and every writer stubbed, no
network) and the browse month picker (ctx:crmmoney:backfill).

Vex 2026-10-02: a guest-spot month without the Mac left August at one
session; the hand fix was a logbook with one entry per day from the 💰
money note at ~75€/h. This pins that as the verb: pick the month, answer
the percentage, your cut (prefilled from the note - the note holds HIS
CUT, Vex 2026-11-30, so the amounts are grossed up) and your rate, one
archived logbook; the CRM's own days are skipped.
Run: python3 tests/test_money_backfill.py
"""
if __name__ != "__main__":      # imported by unittest: tests/harness.py
    import harness
    load_tests = harness.script_suite(__file__)
else:
    import os
    import sys
    from datetime import date

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.path.insert(0, os.path.join(ROOT, "Scripts"))
    os.environ["crm_records_list_id"] = "6a4e50e9842a1194a7c681e1"
    os.environ["crm_list_id"] = "69fed9d51fe6d10d8510bf15"

    import money_backfill as mb         # noqa: E402

    FAILS, COUNT = [], [0]

    def check(name, cond, detail=""):
        COUNT[0] += 1
        if cond:
            print(f"  ok  {name}")
        else:
            print(f"FAIL  {name}  {detail}")
            FAILS.append(name)

    # the real August note, verbatim
    AUG = ("---\n# ::3490::\n---\n# Week1 (01-02)\n\t* 1st Sat - 20\n\t* 2nd Sun - 125\n\t* ::145::\n---\n"
           "## Week 2 (03-10)\n\t* 3rd Mon - 275\n\t* 4th Tue - 160\n\t* 5th Wed - 60\n\t* 6th Thu - 0\n"
           "\t* 7th Fri - 0\n\t* 8th Sat - 0\n\t* 9th Sun - 0\n\t* ::495::\n---\n## Week 3 (10-17)\n"
           "\t* 10th Mon - 0\n\t* 11th Tue - 0\n\t* 12th Wed - 195\n\t* 13th Thu - 80\n\t* 14th Fri - 0\n"
           "\t* 15th Sat - 110\n\t* 16th Sun - 150\n\t* ::535::\n---\n## Week 4 (17-23)\n\t* 17th Mon - 250\n"
           "\t* 18th Tue - 210\n\t* 19th Wed - 0\n\t* 20th Thu - 180\n\t* 21st Fri - 210\n\t* 22nd Sat - 490\n"
           "\t* 23rd Sun - 380\n\t* ::1720::\n---\n## Week 5 (24-30)\n\t* 24th Mon - 0\n\t* 25th Tue - 120\n"
           "\t* 26th Wed - 0\n\t* 27th Thu - 0\n\t* 28th Fri - 0\n\t* 29th Sat - 125\n\t* 30th Sun - 350\n"
           "\t* 31st Mon - 0\n\t* ::595::\n---\n# Total = ~::3490::~")
    TODAY = date(2026, 10, 2)

    # ── the parser ─────────────────────────────────────────────────────
    days = mb.parse_day_amounts(AUG, 2026, 8)
    check("18 money days, zero days skipped", len(days) == 18, sorted(days))
    check("the days add up to the note's total", sum(days.values()) == 3490, sum(days.values()))
    check("1st/2nd/3rd/22nd ordinals all read", days[1] == 20 and days[2] == 125 and days[3] == 275 and days[22] == 490)
    check("week sums and the title total never read as days", 145 not in days.values() or days.get(1) == 20)
    check("note total from the title tail", mb.note_total("2026 August • MT - 3490", "") == 3490)
    check("note total from the # ::N:: line when the title has none", mb.note_total("2026 August", AUG) == 3490)
    check("no total at all → None", mb.note_total("2026 August", "nothing") is None)
    check("a day the month does not have is ignored", mb.parse_day_amounts("* 31st - 50", 2026, 9) == {})
    check("dash bullets and no weekday read too", mb.parse_day_amounts("- 4th - 90\n* 5th Tue - 10", 2026, 8) == {4: 90, 5: 10})
    # the real November 2026 note, verbatim: ISO day lines, a bullet, blank days, highlighted week sums
    NOV = ("- 2026-11-01 Sun • 0\n=={#FFE500}**W1\\=0**==\n---\n- 2026-11-02 Mon • 0\n- 2026-11-06 Fri • 0\n- 2026-11-07 Sat • 310\n- 2026-11-08 Sun • \n"
           "=={#FFE500}**W2\\=310**==\n---\n- 2026-11-14 Sat • 225\n=={#FFE500}**W3\\=225**==\n---\n- 2026-11-16 Mon • 250\n- 2026-11-17 Tue • 150\n"
           "- 2026-11-20 Fri • 115\n- 2026-11-21 Sat • 165\n- 2026-11-22 Sun • 150\n=={#FFE500}**W4\\=**===={#FFE500}830==\n---\n- 2026-11-23 Mon • 120\n"
           "- 2026-11-24 Tue • 90\n- 2026-11-25 Wed • 85\n- 2026-11-26 Thu • 180\n- 2026-11-27 Fri • \n=={#FFE500}**W5\\=**===={#FFE500}475==\n---\n- 2026-11-30 Mon • \n**W6\\=**")
    nov = mb.parse_day_amounts(NOV, 2026, 11)
    check("ISO day lines ('- 2026-11-07 Sat • 310') read: 11 money days adding up to the title's 1,840", len(nov) == 11 and sum(nov.values()) == 1840 and nov[7] == 310 and nov[26] == 180, nov)
    check("blank days, zero days and the week sums never read as days", 830 not in nov.values() and 475 not in nov.values() and 1 not in nov and 8 not in nov, nov)
    check("an ISO line of another month is ignored", mb.parse_day_amounts("- 2026-10-31 Sat • 500\n- 2026-11-03 Tue • 40", 2026, 11) == {3: 40})
    check("both shapes in one note add up", mb.parse_day_amounts("* 3rd Mon - 275\n- 2026-08-04 Tue • 160", 2026, 8) == {3: 275, 4: 160})

    # ── typed amounts ──────────────────────────────────────────────────
    check("3490 / 3490€ / 3 490 / 3.490,50", [mb.parse_amount(x) for x in ("3490", "3490€", "3 490", "3.490,50")] == [3490, 3490, 3490, 3490.5])
    check("'75,5' is 75.5 and garbage is None", mb.parse_amount("75,5") == 75.5 and mb.parse_amount("abc") is None)
    check("'1,840' / '2,550' / '1.840' are thousands, '1,250.50' a US decimal", [mb.parse_amount(x) for x in ("1,840", "2,550", "1.840", "1,250.50", "2,5", "250.50")] == [1840, 2550, 1840, 1250.5, 2.5, 250.5], [mb.parse_amount(x) for x in ("1,840", "2,550", "1.840", "1,250.50", "2,5", "250.50")])
    check("note total: the title's '1,840' reads 1840 (it read 1.84 until 2026-11-30: the October 2.55€ logbook)", mb.note_total("2026 November • MT - 1,840", "") == 1840 and mb.note_total("2026 October • MT - 2,550", "") == 2550)
    check("gross: 310 at 50% → 620, 115 at 60% → 191.67, no percentage or 100% → his cut IS the total", mb.gross(310, 50) == 620 and mb.gross(115, 60) == 191.67 and mb.gross(100, None) == 100 and mb.gross(100, 100) == 100 and mb.gross(None, 50) is None)
    check("fmt_amount: plain numbers, never scientific, no dangling zero", mb.fmt_amount(2550.0) == "2550" and mb.fmt_amount(191.666) == "191.67" and mb.fmt_amount(1234567.5) == "1234567.5" and mb.fmt_amount(2.5) == "2.5")

    # ── the plan ───────────────────────────────────────────────────────
    plan = mb.plan_entries(2026, 8, 3490, 75, days=days, today=TODAY, pct=50)
    entries, hours, mode = plan.entries, plan.hours, plan.mode
    check("days mode when the note carries the cut", mode == "days" and len(entries) == 18)
    check("S1..S18 by date", [e[1] for e in entries] == [f"S{i}" for i in range(1, 19)] and entries[0][0] == "2026-08-01" and entries[-1][0] == "2026-08-30")
    check("quarter-hour durations in the entry shape, hours = cut / rate", entries[0][2] == "0h15" and entries[13][2] == "6h30", [e[2] for e in entries])
    check("amounts GROSSED UP at the percentage: the 22nd's 490 cut is a 980 charge", entries[13][3] == "980" and entries[0][3] == "40", (entries[13], entries[0]))
    check("46.5h over the month, so 🫵 ~75€/h; the plan's share is the note's cut, nothing held by the CRM", hours == 46.5 and plan.share == 3490 and plan.held == 0 and plan.skipped == [], (hours, plan.share, plan.held))
    p2 = mb.plan_entries(2026, 8, 3000, 75, days=days, today=TODAY, pct=50)
    check("note disagrees with the typed cut → one lump entry on the last day, grossed up", p2.mode == "lump" and p2.entries == [("2026-08-31", "S1", "40h00", "6000")] and p2.share == 3000, p2.entries)
    p3 = mb.plan_entries(2026, 8, 3490, 75, days={}, today=TODAY, pct=50)
    check("no note → one lump entry", p3.mode == "lump" and p3.entries[0][3] == "6980" and p3.hours == 46.5, (p3.entries, p3.hours))
    p4 = mb.plan_entries(2026, 10, 600, 100, days={}, today=TODAY)
    check("the current month lands on today, not its last day; no percentage = his cut is the total", p4.entries[0][0] == "2026-10-02" and p4.entries[0][3] == "600", p4.entries)
    # the CRM's own days stay the CRM's
    p5 = mb.plan_entries(2026, 8, 3490, 75, days=days, today=TODAY, pct=50, taken={22: 490.0, 23: 100.0, 6: 50.0})
    check("a note day the CRM already holds is skipped, the rest renumbered S1..S16", len(p5.entries) == 16 and [e[1] for e in p5.entries] == [f"S{i}" for i in range(1, 17)] and not any(e[0] in ("2026-08-22", "2026-08-23") for e in p5.entries), [e[0] for e in p5.entries])
    check("the skipped days are reported with both figures; the plan's share is what is added; held = the CRM's whole month", p5.skipped == [(22, 490, 490.0), (23, 380, 100.0)] and p5.share == 3490 - 490 - 380 and p5.held == 640.0, (p5.skipped, p5.share, p5.held))
    check("differs: only the day where the note's cut and the CRM's share disagree", mb.differs(p5.skipped) == [(23, 380, 100.0)], mb.differs(p5.skipped))
    p6 = mb.plan_entries(2026, 8, 3000, 75, days=days, today=TODAY, pct=50, taken={5: 500.0})
    check("a lump is reduced by what the CRM already holds that month", p6.mode == "lump" and p6.entries == [("2026-08-31", "S1", "33h15", "5000")] and p6.share == 2500 and p6.held == 500, p6)
    p7 = mb.plan_entries(2026, 8, 400, 75, days={}, today=TODAY, pct=50, taken={5: 500.0})
    check("the CRM already holds more than the cut typed → nothing to add", p7.entries == [] and p7.share == 0 and p7.held == 500, p7)
    p8 = mb.plan_entries(2026, 8, 3490, 75, days=days, today=TODAY, pct=50, taken=dict(days))
    check("every note day already in the CRM → nothing to add, all 18 reported", p8.entries == [] and len(p8.skipped) == 18 and p8.mode == "days", (p8.entries, len(p8.skipped)))
    check("a tiny amount is still a quarter hour", mb.quarter_hours(1, 75) == 0.25 and mb.duration_str(0.25) == "0h15")
    check("2.25h → 2h15, 5h → 5h00", mb.duration_str(2.25) == "2h15" and mb.duration_str(5) == "5h00")
    check("month choices: this month first, 25 rows, year rolls", mb.month_choices(TODAY)[:3] == [(2026, 10), (2026, 9), (2026, 8)] and len(mb.month_choices(TODAY)) == 25 and (2025, 12) in mb.month_choices(TODAY))
    check("titles", mb.logbook_title(2026, 8) == "Guest spot • August 2026" and mb.month_label(2026, 8) == "Aug 2026")

    # ── the verb, every door stubbed ───────────────────────────────────
    import xact                          # noqa: E402
    import crm_records as cr             # noqa: E402
    import areas                         # noqa: E402

    LOG = []
    NOTES = []            # records notes the fake CRM holds
    ANSWERS = []          # queued dialog answers
    MONEY_NOTES = [{"id": "mn1", "kind": "NOTE", "projectId": "6a4bd07e4e3c910368319b6d",
                    "title": "2026 August • MT - 3490", "content": AUG}]

    class _CS:
        def get(self, k):
            return list(MONEY_NOTES) if k == "all_notes" else []
    xact.cache_store = _CS()
    xact._records_ready = lambda: True
    xact._crm_say = lambda msg: LOG.append(("say", msg))
    xact._ask = lambda prompt, **kw: (LOG.append(("ask", prompt, kw.get("default"))) or ANSWERS.pop(0))

    cr.records_notes = lambda tag=None: [n for n in NOTES if not tag or tag in (n.get("tags") or [])]
    cr.create_customer = lambda name, **kw: (LOG.append(("cust", name)) or {"id": "c1", "title": f"👤 {name}", "tags": [areas.CUSTOMER_TAG]})
    def _create_logbook(cust, tattoo, started=None, **kw):
        LOG.append(("logbook", cust["id"], tattoo, started))
        return {"id": "lb1", "title": f"🎨 {cust['title'][2:]} • {tattoo}", "content": "👤 x · Started %s · Finished -\nPaid: - · 0 sessions\n\n## Sessions\n\n## Notes\n" % started}
    cr.create_logbook = _create_logbook
    cr._patch_cache = lambda tid, **f: LOG.append(("cache", tid))
    cr.append_session = lambda pid, tid, marker, duration="", charged="", text="", when=None, cut=None: (LOG.append(("entry", when, marker, duration, charged, bool(text), cut)) or ("", "", 0, ""))
    cr.finish_logbook = lambda pid, tid, when=None: LOG.append(("finish", tid, when))
    class _API:
        def update_task(self, tid, pid, current=None, **f):
            LOG.append(("update", tid, "🎬 ➖" in f.get("content", "")))
        def get_project_data(self, pid):
            LOG.append(("live", pid)); return {"tasks": []}
    cr._api = lambda: _API()

    def run(ym, answers):
        LOG.clear(); ANSWERS[:] = answers
        xact.moneybackfill(ym)
        return list(LOG)

    log = run("2026-08", ["", "", ""])      # OK through all three questions
    asks = [x for x in log if x[0] == "ask"]
    check("🫵 the percentage question comes FIRST, prefilled with the global cut", "percentage" in asks[0][1] and asks[0][2] == "50" and "(OK = 50%" in asks[0][1], asks)
    check("the cut question is prefilled from the money note and says so", "your cut" in asks[1][1] and asks[1][2] == "3490" and "3490 from the money note" in asks[1][1], asks)
    check("the rate question is HIS rate and defaults to 75", "per hour for you" in asks[2][1] and asks[2][2] == "75", asks)
    check("the Guest spot customer is created when missing", ("cust", "Guest spot") in log)
    check("the logbook is born 'August 2026' started on the first money day", ("logbook", "c1", "August 2026", "2026-08-01") in log, log)
    check("the 🎬 ➖ header is written", ("update", "lb1", True) in log)
    ents = [x for x in log if x[0] == "entry"]
    check("18 entries, one per money day, S1..S18", len(ents) == 18 and [e[2] for e in ents] == [f"S{i}" for i in range(1, 19)], ents[:3])
    check("only the first entry carries the explanation", [e[5] for e in ents] == [True] + [False] * 17)
    check("the 22nd reads 6h30 · 980 (the note's 490 cut grossed up), at the 50% answered", ("entry", "2026-08-22", "S14", "6h30", "980", False, 50.0) in log, [x for x in log if x[0] == "entry"][13:14])
    check("finished on the last money day", ("finish", "lb1", "2026-08-30") in log)
    say = [x for x in log if x[0] == "say"][-1][1]
    check("the toast says what landed: his cut first, the charged total after", "Aug 2026 backfilled" in say and "🫵 3490€ · 6980€ total (50%)" in say and "18 days from the money note" in say and "46.5h" in say and "🫵 ~75€/h" in say, say)
    check("no live read when the cache holds the note", not any(x[0] == "live" for x in log))
    # the CRM already holds two of the note's days: one agreeing, one not
    NOTES.append({"id": "s22", "projectId": "arch", "title": "🏛️ Someone • Thing", "tags": [areas.ARCHIVE_TAG],
                  "content": "👤 x · Started 2026-08-22 · Finished 2026-08-22\nPaid: 980€ · 1 session\n\n## Sessions\n\n### 2026-08-22 · S1 · 6h · 980 · 🫵 50%\n\n## Notes\n"})
    NOTES.append({"id": "s23", "projectId": "arch", "title": "🏛️ Other • Thing", "tags": [areas.ARCHIVE_TAG],
                  "content": "👤 x · Started 2026-08-23 · Finished 2026-08-23\nPaid: 100€ · 1 session\n\n## Sessions\n\n### 2026-08-23 · S1 · 2h · 100\n\n## Notes\n"})
    log = run("2026-08", ["", "", ""])
    ents = [x for x in log if x[0] == "entry"]
    say = [x for x in log if x[0] == "say"][-1][1]
    check("the CRM's own days are skipped: 16 entries, the 22nd and 23rd left to the CRM", len(ents) == 16 and not any(e[1] in ("2026-08-22", "2026-08-23") for e in ents) and [e[2] for e in ents] == [f"S{i}" for i in range(1, 17)], [e[1] for e in ents])
    check("the toast names the skipped days and the one that differs (note 380 · CRM 🫵 50)", "16 days from the money note · 2 already in the CRM (1 differs: 23 Aug)" in say and "🫵 2620€ · 5240€ total (50%)" in say, say)
    NOTES[:] = [n for n in NOTES if n["id"] not in ("s22", "s23")]

    log = run("2026-08", ["", "2000", "100"])   # typed total disagrees with the note
    ents = [x for x in log if x[0] == "entry"]
    check("a cut the note does not carry → one lump entry at the typed rate, grossed up", ents == [("entry", "2026-08-31", "S1", "20h00", "4000", True, 50.0)], ents)

    MONEY_NOTES.clear()
    log = run("2026-07", ["", "1500", ""])     # no note anywhere
    check("no note: the cache miss is followed by ONE live read of the money list", [x for x in log if x[0] == "live"] == [("live", "6a4bd07e4e3c910368319b6d")])
    asks = [x for x in log if x[0] == "ask"]
    check("no note: the cut question has no prefill", asks[1][2] == "" and "money note" not in asks[1][1], asks)
    ents = [x for x in log if x[0] == "entry"]
    check("no note: one entry on the month's last day, 20h at 🫵 75, the 1500 cut a 3000 charge", ents == [("entry", "2026-07-31", "S1", "20h00", "3000", True, 50.0)], ents)
    log = run("2026-07", ["60", "1500", ""])  # a typed percentage
    ents = [x for x in log if x[0] == "entry"]
    say = [x for x in log if x[0] == "say"][-1][1]
    check("a typed percentage lands on the entry, grosses the cut up and shows in the toast", ents and ents[0][6] == 60.0 and ents[0][4] == "2500" and "🫵 1500€ · 2500€ total (60%)" in say, (ents, say))
    log = run("2026-07", ["abc", "1500", ""])
    ents = [x for x in log if x[0] == "entry"]
    check("a percentage that does not parse → the default offered applies (50)", ents and ents[0][6] == 50.0 and ents[0][4] == "3000", ents)

    log = run("2026-07", [None])
    check("Esc on the percentage cancels, nothing written", ("say", "Cancelled") in log and not any(x[0] in ("cust", "logbook", "entry") for x in log))
    log = run("2026-07", ["", ""])
    check("empty cut with no note cancels", any(x[0] == "say" and "no cut" in x[1] for x in log) and not any(x[0] == "entry" for x in log))
    log = run("2099-01", [])
    check("a future month is refused", any("not happened" in x[1] for x in log if x[0] == "say"))
    log = run("2026-13", [])
    check("a bad month is refused", any("Bad month" in x[1] for x in log if x[0] == "say"))
    # ── redo: a month already backfilled is done AGAIN, its entries replaced ──
    # (Vex 2026-11-05: "I need to be able to adjust the entry more than once")
    OLD = ("👤 [👤 Guest spot](https://ticktick.com/webapp/#p/x/tasks/c1) · Started 2026-07-31 · Finished 2026-07-31\n"
           "Paid: 1500€ · 1 session\n🎬 ➖\n\n## Sessions\n\n### 2026-07-31 · S1 · 20h00 · 1500 · 🫵 60%\n"
           "Backfilled as one entry, hours set at ~75€/h.\n\n## Notes\n- kept line\n")
    NOTES.append({"id": "old", "projectId": "arch", "title": "🏛️ Guest spot • July 2026", "tags": [areas.ARCHIVE_TAG], "content": OLD})
    _REAL_REPLACE = cr.replace_sessions
    cr.replace_sessions = lambda pid, tid, body, started=None, finished=None: (LOG.append(("replace", pid, tid, body, started, finished)) or ("", "1800€", 1))
    log = run("2026-07", ["", "1080", "90"])
    asks = [x for x in log if x[0] == "ask"]
    check("redo: the percentage question is prefilled with the logbook's own 🫵", "percentage" in asks[0][1] and asks[0][2] == "60", asks)
    check("redo: the cut question is prefilled with the logbook's SHARE (60% of 1500)", asks[1][2] == "900" and "as backfilled" in asks[1][1] and "money note" not in asks[1][1], asks)
    check("redo: the rate question is prefilled with the logbook's own 🫵 rate (900 / 20h)", asks[2][2] == "45" and "as backfilled" in asks[2][1], asks)
    rep = [x for x in log if x[0] == "replace"]
    check("redo: ONE write replaces the Sessions section, Started/Finished restamped, the 🫵 kept, the 1080 cut a 1800 charge at 12h",
          rep == [("replace", "arch", "old", "### 2026-07-31 · S1 · 12h00 · 1800 · 🫵 60%\nBackfilled as one entry at 🫵 60%, hours set at 🫵 ~90€/h.", "2026-07-31", "2026-07-31")], rep)
    check("redo: nothing created, nothing appended, nothing re-finished", not any(x[0] in ("cust", "logbook", "entry", "finish") for x in log), log)
    say = [x for x in log if x[0] == "say"][-1][1]
    check("redo: the toast says again + what was replaced", "Jul 2026 backfilled again" in say and "1 old entry replaced" in say and "🫵 1080€ · 1800€ total (60%)" in say and "🫵 ~90€/h" in say, say)
    log = run("2026-07", ["", "", ""])       # OK through all three: the old figures again
    rep = [x for x in log if x[0] == "replace"]
    check("redo: OK-OK-OK rewrites the same figures (a no-op redo is harmless)", rep and rep[0][3].startswith("### 2026-07-31 · S1 · 20h00 · 1500 · 🫵 60%"), rep)
    log = run("2026-07", ["70", "", ""])
    rep = [x for x in log if x[0] == "replace"]
    check("redo: a new percentage replaces the old one on the entries and regrosses the same cut (900 at 70% = 1285.71)", rep and "· 1285.71 · 🫵 70%" in rep[0][3] and "60%" not in rep[0][3], rep)
    MONEY_NOTES[:] = [{"id": "mn1", "kind": "NOTE", "projectId": "6a4bd07e4e3c910368319b6d",
                       "title": "2026 August • MT - 3490", "content": AUG}]
    NOTES.append({"id": "aug", "projectId": "arch", "title": "🏛️ Guest spot • August 2026", "tags": [areas.ARCHIVE_TAG],
                  "content": OLD.replace("2026-07-31", "2026-08-31").replace("20h00 · 1500 · 🫵 60%", "40h00 · 3000").replace("1500€", "3000€")})
    log = run("2026-08", ["", "", ""])
    asks = [x for x in log if x[0] == "ask"]
    check("redo: the cut is prefilled with the logbook's share (3000 at the global 50) and the money note's figure is named when it disagrees", asks[1][2] == "1500" and "the money note says 3490" in asks[1][1], asks)
    rep = [x for x in log if x[0] == "replace"]
    check("redo: OK keeps the backfilled 1500 cut (the note's days do not add up to it → one lump of 3000 at 🫵 50%)", rep and rep[0][3].startswith("### 2026-08-31 · S1 · ") and "· 3000 · 🫵 50%" in rep[0][3], rep)
    log = run("2026-08", ["", "3490", "75"])
    rep = [x for x in log if x[0] == "replace"]
    check("redo: typing the note's cut gives the 18 days again, each grossed up at the percentage (this logbook has none: the global 50)", rep and rep[0][3].count("### ") == 18 and rep[0][3].count("· 🫵 50%") == 18 and "· 6h30 · 980 · 🫵 50%" in rep[0][3] and rep[0][4] == "2026-08-01" and rep[0][5] == "2026-08-30", rep and rep[0][3][:60])
    class _Boom(Exception):
        pass
    def _boom(*a, **k):
        raise _Boom("write boom")
    cr.replace_sessions = _boom
    log = run("2026-07", ["", "1080", "90"])
    check("redo: a failed write is a toast, nothing else written", any("redo FAILED" in x[1] for x in log if x[0] == "say") and not any(x[0] in ("cust", "logbook", "entry") for x in log), log)
    NOTES[:] = [n for n in NOTES if n["id"] != "aug"]
    MONEY_NOTES.clear()

    # ── the picker screen ──────────────────────────────────────────────
    import browse                        # noqa: E402
    import datetime as _dt
    browse._records_gate = lambda: None
    cr.all_entries = lambda: [("2026-08-15", True, 3490.0, "€", False, 2790)]
    cr.cut_percent = lambda: 0

    class _Frozen(date):
        @classmethod
        def today(cls):
            return cls(2026, 10, 2)
    _real = _dt.date
    _dt.date = _Frozen
    MONEY_NOTES[:] = [{"id": "mn1", "kind": "NOTE", "projectId": "6a4bd07e4e3c910368319b6d",
                       "title": "2026 August • MT - 3,490", "content": AUG}]
    _real_cs = browse.cache_store
    browse.cache_store = _CS()
    try:
        rows = browse.render_crmmoney("backfill", "")
        home = browse.render_crmmoney("", "")
    finally:
        _dt.date = _real
        browse.cache_store = _real_cs
        MONEY_NOTES.clear()
    rows = [r for r in rows if r.get("uid") != "back"]
    check("picker: this month first, 25 months", rows[0]["uid"] == "bf-2026-10" and len(rows) == 25, [r["uid"] for r in rows[:3]])
    aug = next(r for r in rows if r["uid"] == "bf-2026-08")
    check("picker: a month shows what the CRM holds", "3490€" in aug["title"] and "1 session" in aug["title"] and "46.5h" in aug["title"], aug["title"])
    check("picker: the money note's cut sits beside the CRM's figures (the title's '3,490' read right)", "💰 note 🫵 3490" in aug["title"], aug["title"])
    check("picker: a month without a money note has no note chip", "💰 note" not in next(r for r in rows if r["uid"] == "bf-2026-09")["title"])
    check("picker: ⏎ fires the verb for that month", aug["arg"] == "xact:moneybackfill:2026-08")
    jul = next(r for r in rows if r["uid"] == "bf-2026-07")
    check("picker: a month already backfilled is marked, LIVE, and says what a redo replaces",
          "✅ backfilled" in jul["title"] and jul["valid"] is True and "redo" in jul["subtitle"] and "its 1 entry replaced" in jul["subtitle"]
          and jul["arg"] == "xact:moneybackfill:2026-07", jul)
    check("picker: a month never backfilled says the first road", "backfilled" not in aug["title"] and aug["subtitle"] == "⏎ percentage → your cut → your rate → one archived logbook", aug)
    check("picker: dead chords pinned", all(r["mods"]["shift"]["valid"] is False and r["mods"]["alt"]["valid"] is False for r in rows))
    bf = next(r for r in home if r.get("uid") == "mo-backfill")
    last = [r for r in home if r.get("uid") != "back"][-1]
    check("home: 🕰 Backfill a month is the last row and drills the picker", last["uid"] == "mo-backfill" and bf["arg"] == "xact:crmbrowse:ctx:crmmoney:backfill", [r.get("uid") for r in home])

    # ── the rewrite itself: pure, then over a fake api ─────────────────
    body = mb.render_sessions([("2026-08-01", "S1", "0h15", "20"), ("2026-08-02", "S2", "1h45", "125")],
                              "Backfilled from the 💰 money note, hours set at ~75€/h.")
    check("render_sessions: blocks a blank line apart, the first carrying the text",
          body == "### 2026-08-01 · S1 · 0h15 · 20\nBackfilled from the 💰 money note, hours set at ~75€/h.\n\n### 2026-08-02 · S2 · 1h45 · 125", body)
    check("render_sessions: a percentage rides every entry",
          mb.render_sessions([("2026-08-01", "S1", "0h15", "20"), ("2026-08-02", "S2", "1h45", "125")], cut=62.5)
          == "### 2026-08-01 · S1 · 0h15 · 20 · 🫵 62.5%\n\n### 2026-08-02 · S2 · 1h45 · 125 · 🫵 62.5%")
    new = cr._set_section(OLD, "## Sessions", body)
    check("_set_section: the old entries are gone, the new ones in, the header and ## Notes untouched",
          "20h00 · 1500" not in new and "S2 · 1h45 · 125" in new and new.startswith("👤 [") and new.endswith("## Notes\n- kept line\n"), new)
    check("_set_section: a note without the heading gets it appended", cr._set_section("head\n", "## Sessions", "### x").endswith("## Sessions\n\n### x\n"), cr._set_section("head\n", "## Sessions", "### x"))
    check("_set_section: the last section is replaced cleanly", cr._set_section("head\n\n## Notes\n- a\n", "## Notes", "- b") == "head\n\n## Notes\n\n- b\n", cr._set_section("head\n\n## Notes\n- a\n", "## Notes", "- b"))
    LIVE = {"id": "old", "projectId": "arch", "title": "🏛️ Guest spot • July 2026", "content": OLD, "tags": [areas.ARCHIVE_TAG]}
    class _API2:
        def __init__(self):
            self.writes = []
        def get_task(self, pid, tid):
            return dict(LIVE)
        def update_task(self, tid, pid, current=None, **f):
            self.writes.append((tid, pid, f.get("content")))
            return dict(LIVE, **f)
    api2 = _API2()
    cr._api = lambda: api2
    cr.replace_sessions = _REAL_REPLACE
    cr._fresher_content = lambda tid, live: live
    cr.sync_customer_bullet = lambda lb: LOG.append(("bullet", lb.get("id"), lb.get("content")))
    LOG.clear()
    content, money, n = cr.replace_sessions("arch", "old", body, started="2026-08-01", finished="2026-08-02")
    check("replace_sessions: one write, Paid recomputed, Started/Finished restamped, bullet synced off the new content",
          len(api2.writes) == 1 and api2.writes[0][:2] == ("old", "arch") and "Paid: 145€ · 2 sessions" in content
          and "Started 2026-08-01 · Finished 2026-08-02" in content and money == "145€" and n == 2
          and ("bullet", "old", content) in LOG and ("cache", "old") in LOG, (content, money, n, LOG))
    check("replace_sessions: the money the screens read is the new set", [e[2] for e in [[x.strip() for x in m.group(1).split("·")] for m in cr.ENTRY_RE.finditer(content)]] == ["0h15", "1h45"], content)

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", FAILS)
        sys.exit(1)
