#!/usr/bin/env python3
"""📕 Backlog import opens on Quick or Detailed (Vex 2026-12-02: "can we make
it as a first prompt that it asks me 'quick entry' or 'detailed'. When I
choose quick, it skips contacts and everything else but customer, project
name, date, charged and percentage. It assumes tattoo is finished as well").
Quick = customer (a 🆕 name created bare, no contact chain) → tattoo → total
→ 🫵 percentage (priced only) → date → time; finished, S1 and 🎬 ➖ assumed
and written. Detailed = the whole chain as it was. And since 2026-12-03 (Vex:
"When backfilling a tattoo, it does not show in a calendar. It would be nice
if it did. As a finished task ... another dialog after date which asks for
the time ... 11-7 prefilled ready to press enter") both modes ask the
session's hours after the date and leave ONE finished S<k> task in the CRM
calendar, its completion stamp backdated to the span's end. Pure: every
dialog faked, fake api clients under the writes, no network.

    python3 tests/test_backlog_import.py
"""
if __name__ != "__main__":      # imported by unittest: tests/harness.py
    import harness
    load_tests = harness.script_suite(__file__)
else:
    import inspect
    import os
    import re
    import sys
    import types
    from datetime import datetime, timezone

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.path.insert(0, os.path.join(ROOT, "Scripts"))
    os.environ["crm_records_list_id"] = "6a4e50e9842a1194a7c681e1"
    os.environ["crm_list_id"] = "69fed9d51fe6d10d8510bf15"
    os.environ["crm_records_tags"] = "🗂️Customer, 🗂️Logbook, 🗂️Lead, 🗂️Archive"
    os.environ.pop("crm_cut", None)                 # the global default: 50

    import areas                        # noqa: E402
    import crm_records as cr            # noqa: E402
    import dateutil as du               # noqa: E402
    import dispatch                     # noqa: E402
    import xact                         # noqa: E402

    REC = "6a4e50e9842a1194a7c681e1"
    CRM = "69fed9d51fe6d10d8510bf15"
    FAILS, COUNT = [], [0]

    def check(name, cond, detail=""):
        COUNT[0] += 1
        if cond:
            print(f"  ok   {name}")
        else:
            FAILS.append(name)
            print(f"  FAIL {name}" + (f"\n       {detail}" if detail != "" else ""))

    # ── 0. the span grammar ────────────────────────────────────────────────
    P = du.parse_time_span
    check("11-7 = 11:00 to 19:00 (the afternoon rule)", P("11-7") == ((11, 0), (19, 0)), P("11-7"))
    check("9-5 → 17:00 · 12-8 → 20:00 · 10-6:30 → 18:30", P("9-5") == ((9, 0), (17, 0)) and P("12-8") == ((12, 0), (20, 0)) and P("10-6:30") == ((10, 0), (18, 30)), (P("9-5"), P("12-8"), P("10-6:30")))
    check("7-11 stays a morning, 11-19 is read as typed", P("7-11") == ((7, 0), (11, 0)) and P("11-19") == ((11, 0), (19, 0)))
    check("spaces, en dash, em dash, 'to' all read", P("11 - 7") == P("11 – 7") == P("11 — 7") == P("11 to 7") == ((11, 0), (19, 0)))
    check("minutes with : . or h, a trailing h, 4-digit times", P("11:30-18") == ((11, 30), (18, 0)) and P("11.30-18h") == ((11, 30), (18, 0)) and P("11h-19h") == ((11, 0), (19, 0)) and P("1130-1900") == ((11, 30), (19, 0)))
    check("am/pm words", P("11am-7pm") == ((11, 0), (19, 0)) and P("10a-2p") == ((10, 0), (14, 0)) and P("12am-3am") == ((0, 0), (3, 0)) and P("1pm-2pm") == ((13, 0), (14, 0)))
    check("a lone time is a point", P("11") == ((11, 0), (11, 0)) and P("14:30") == ((14, 30), (14, 30)))
    check("garbage, an end that never comes, three parts: None", P("") is None and P("abc") is None and P("13-1") is None and P("11-7-9") is None and P("25-7") is None and P("11:60-19") is None and P("11-11") is None)

    ORIG_CHOOSE_CUSTOMER = xact._choose_customer
    ORIG_CONTENT_DEST = xact.content_dest
    ORIG_CAL = xact._import_calendar_task
    ORIG_BACKDATE = xact._backdate_completion
    LOG, ANS, MODE, STATE = [], [], ["Quick"], ["Finished"]
    CUST = {"id": "c1", "title": "👤 Ana", "tags": [areas.CUSTOMER_TAG]}

    def fake_dialog(prompt, buttons, default, giveup=None):
        LOG.append(("dialog", prompt.split("\n")[0], tuple(buttons), default))
        if "quick or detailed" in prompt:
            return MODE[0]
        return STATE[0]

    xact._records_ready = lambda: True
    xact._crm_say = lambda msg: LOG.append(("say", msg))
    xact._choose_customer = lambda prompt, contact=True: (LOG.append(("customer", prompt, contact)) or CUST)
    xact._ask = lambda prompt, **kw: (LOG.append(("ask", prompt, kw.get("default"))) or ANS.pop(0))
    xact._dialog = fake_dialog
    xact._record_by_id = lambda tid: None
    xact.content_dest = lambda tid, mandatory=False, back="", preset="": LOG.append(("dest", tid, mandatory, preset))
    xact._eagle_archive_folder = lambda tid: LOG.append(("eagle", tid))
    xact._media_selected = lambda: False
    xact._import_calendar_task = lambda lb, k, when, span, charged="", percent=None: (LOG.append(("cal", lb["id"], k, when, span, charged, percent)) or " · 📅 14 Nov 11:00-19:00 ✅")
    cr.customer_display = lambda c: "Ana"
    cr.create_logbook = lambda cust, tattoo, started=None, **kw: {"id": "lb1", "projectId": REC, "title": f"🎨 Ana • {tattoo}", "content": ""}
    cr.append_session = lambda pid, tid, marker, duration="", charged="", text="", when=None, cut=None: (LOG.append(("entry", when, marker, charged, cut, text)) or ("", "", 0, ""))
    cr.finish_logbook = lambda pid, tid, when=None: LOG.append(("finish", tid, when))

    def imp(answers, mode="Quick", arg="", state="Finished"):
        LOG.clear(); ANS[:] = list(answers); MODE[0] = mode; STATE[0] = state
        xact.crmimport(arg)
        return list(LOG)

    def asks(log):
        return [x for x in log if x[0] == "ask"]

    def dialogs(log):
        return [x for x in log if x[0] == "dialog"]

    def says(log):
        return [x[1] for x in log if x[0] == "say"]

    def kinds(log):
        return [x[0] for x in log]

    # ── 1. the first prompt ────────────────────────────────────────────────
    log = imp(["Fox", "450", "", "2026-11-14", "11-7"])
    d = dialogs(log)
    check("the FIRST thing asked is quick or detailed, before the customer", log[0][0] == "dialog" and "quick or detailed" in log[0][1], log[:2])
    check("buttons Cancel · Detailed · Quick, Quick the default", d[0][2] == ("Cancel", "Detailed", "Quick") and d[0][3] == "Quick", d)
    check("quick: that is the ONLY dialog (no state question)", len(d) == 1, d)
    check("the prompt names what quick assumes and the time question", all(w in xact._IMPORT_MODE_PROMPT for w in ("finished", "1 session", "🎬", "contact", "→ time", "Detailed: every question")), xact._IMPORT_MODE_PROMPT)

    # ── 2. quick: the answers, the assumptions, the calendar task ──────────
    a = asks(log)
    check("quick: customer picked WITHOUT the contact chain", ("customer", "Backlog tattoo - which customer?", False) in log, log)
    check("quick: tattoo → total → 🫵 percentage → date → time, nothing else", [x[1][:14] for x in a] == ["Ana - tattoo /", "Total paid? (O", "What is your p", "When was it? D", "What time was "], a)
    check("quick: no sessions question", not any("How many sessions" in x[1] for x in a), a)
    check("quick: the percentage prefilled with the global 50", a[2][2] == "50", a)
    check("the time question is prefilled 11-7 and says what blank and Esc do", a[4][2] == "11-7" and "11:00 to 19:00" in a[4][1] and "blank = no calendar task" in a[4][1] and "Esc cancels" in a[4][1], a[4])
    check("quick: S1 on the typed date with the percentage, the usual text", ("entry", "2026-11-14", "S1", "450", 50.0, "Backlog import.") in log, log)
    check("the finished task: S1 on that day with the typed span, the total AND the percentage (his cut rides the title), right after the entry", ("cal", "lb1", 1, "2026-11-14", ((11, 0), (19, 0)), "450", 50.0) in log and kinds(log).index("cal") == kinds(log).index("entry") + 1, log)
    check("quick: finished on that date, after the task", ("finish", "lb1", "2026-11-14") in log and kinds(log).index("finish") > kinds(log).index("cal"), log)
    check("quick: 🎬 ➖ written explicitly, no picker (born classified)", ("dest", "lb1", True, "-") in log, log)
    check("quick: archive FIRST, the 🎬 write after (Eagle skeleton under Archive/)", kinds(log).index("finish") < kinds(log).index("dest"), log)
    check("quick: the Eagle archive safety net still runs", ("eagle", "lb1") in log, log)
    check("quick: the toast says quick · 1 session · archived · 🎬 ➖ and ends with the calendar chip", says(log)[-1] == "📕 🎨 Ana • Fox imported · quick · 1 session · archived · 🎬 ➖ · 📅 14 Nov 11:00-19:00 ✅", says(log))

    log = imp(["Fox", "450", "", "2026-11-14", ""])
    check("blank on the time: no calendar task, no chip, everything else as before", "cal" not in kinds(log) and ("finish", "lb1", "2026-11-14") in log and says(log)[-1] == "📕 🎨 Ana • Fox imported · quick · 1 session · archived · 🎬 ➖", log)
    log = imp(["Fox", "450", "", "2026-11-14", "nope", "11-7-9", "10-6"])
    check("an unreadable time is asked again, the third try lands", len([x for x in asks(log) if x[1].startswith("What time")]) == 3 and ("cal", "lb1", 1, "2026-11-14", ((10, 0), (18, 0)), "450", 50.0) in log, log)
    log = imp(["Fox", "450", "", "2026-11-14", "nope", "x", "y"])
    check("three unreadable times cancel, nothing created", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "cal", "finish", "dest") for x in log), log)
    log = imp(["Fox", "450", "", "2026-11-14", None])
    check("Esc on the time cancels, nothing created", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "cal", "finish", "dest") for x in log), log)

    log = imp(["Gift", "gift", "2026-11-14", "11-7"])
    check("quick + gift: no percentage question, the entry carries none, the task still comes (no percentage, no tail)", len(asks(log)) == 4 and ("entry", "2026-11-14", "S1", "gift", None, "Backlog import.") in log and ("cal", "lb1", 1, "2026-11-14", ((11, 0), (19, 0)), "gift", None) in log, log)
    log = imp(["Fox", "", "2026-11-14", ""])
    check("quick + skipped price: no percentage question", len(asks(log)) == 4 and ("entry", "2026-11-14", "S1", "", None, "Backlog import.") in log, log)
    log = imp(["Fox", "300", "60", "2024", "11-7"])
    check("quick: a bare year = Jan 1, a typed percentage lands, the task on Jan 1", ("entry", "2024-01-01", "S1", "300", 60.0, "Backlog import.") in log and ("cal", "lb1", 1, "2024-01-01", ((11, 0), (19, 0)), "300", 60.0) in log, log)
    log = imp(["Fox", "300", "", "", "11-7"])
    check("quick: OK on the date = today (None through) for the entry AND the task", ("entry", None, "S1", "300", 50.0, "Backlog import.") in log and ("cal", "lb1", 1, None, ((11, 0), (19, 0)), "300", 50.0) in log, log)

    # ── 3. cancels ─────────────────────────────────────────────────────────
    log = imp(["Fox"], mode="")
    check("Cancel on the first prompt: nothing asked, nothing created", says(log) == ["Cancelled"] and not asks(log) and not any(x[0] in ("customer", "entry", "finish", "dest", "cal") for x in log), log)
    log = imp(["Fox", "300", "", None])
    check("quick: Esc on the date cancels, nothing created", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "finish", "dest", "cal") for x in log), log)
    log = imp(["Fox", None])
    check("quick: Esc on the total cancels", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "finish", "dest") for x in log), log)
    log = imp([""])
    check("quick: an empty tattoo name cancels", says(log) == ["Cancelled"] and not any(x[0] in ("entry", "finish", "dest") for x in log), log)

    # ── 4. detailed: the whole chain as it was, plus the time ─────────────
    log = imp(["Fox", "450", "", "2", "2026-11-14", "10-6"], mode="Detailed")
    a = asks(log)
    check("detailed: customer picked WITH the contact chain", ("customer", "Backlog tattoo - which customer?", True) in log, log)
    check("detailed: tattoo → total → 🫵 → sessions → date → time", [x[1][:14] for x in a] == ["Ana - tattoo /", "Total paid? (O", "What is your p", "How many sessi", "When was it? D", "What time was "], a)
    check("detailed: the state dialog after the time question", [x[1] for x in dialogs(log)] == ["📕 Backlog tattoo - quick or detailed?", "Tattoo state?"] and kinds(log).index("dialog", 1) > max(i for i, x in enumerate(log) if x[0] == "ask"), log)
    check("detailed: S2 on the date, finished, the 🎬 PICKER (no preset)", ("entry", "2026-11-14", "S2", "450", 50.0, "Backlog import.") in log and ("finish", "lb1", "2026-11-14") in log and ("dest", "lb1", True, "") in log, log)
    check("detailed: ONE task, S2, mirroring the one entry, the total on it", [x for x in log if x[0] == "cal"] == [("cal", "lb1", 2, "2026-11-14", ((10, 0), (18, 0)), "450", 50.0)], log)
    check("detailed: the toast as before plus the chip, no quick word", says(log)[-1] == "📕 🎨 Ana • Fox imported · 2 sessions · archived · 📅 14 Nov 11:00-19:00 ✅", says(log))
    log = imp(["Fox", "450", "", "1", "2026-11-14", "11-7"], mode="Detailed", state="Still active")
    check("detailed + still active: no finish, no Eagle archive, the task still made", not any(x[0] in ("finish", "eagle") for x in log) and "cal" in kinds(log) and says(log)[-1] == "📕 🎨 Ana • Fox imported · 1 session · 📅 14 Nov 11:00-19:00 ✅", log)
    log = imp(["Fox", "450", "", "1", "2026-11-14", "11-7"], mode="Detailed", state="")
    check("detailed: Esc on the state cancels, nothing created (no task either)", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "finish", "dest", "cal") for x in log), log)

    # ── 5. the mode as the verb's argument skips the dialog ────────────────
    log = imp(["Fox", "450", "", "2026-11-14", ""], mode="Detailed", arg="quick")
    check("xact:crmimport:quick asks no mode dialog and runs the quick road", not dialogs(log) and ("customer", "Backlog tattoo - which customer?", False) in log and ("dest", "lb1", True, "-") in log, log)
    log = imp(["Fox", "450", "", "1", "2026-11-14", ""], mode="Quick", arg="DETAILED")
    check("xact:crmimport:detailed (any case) runs the detailed road, state asked", [x[1] for x in dialogs(log)] == ["Tattoo state?"] and ("customer", "Backlog tattoo - which customer?", True) in log, log)
    log = imp(["Fox", "450", "", "2026-11-14", ""], mode="Quick", arg="whatever")
    check("an unknown argument asks, as the bare verb does", dialogs(log) and "quick or detailed" in dialogs(log)[0][1], dialogs(log))
    SRC = open(os.path.join(ROOT, "Scripts", "xact.py"), encoding="utf-8").read()
    MAIN = SRC[SRC.index("\ndef main():"):]
    check("main() hands the verb's rest to crmimport", re.search(r'elif verb == "crmimport":\n\s+crmimport\(rest\)', MAIN) is not None)
    BROWSE = open(os.path.join(ROOT, "Scripts", "browse.py"), encoding="utf-8").read()
    row = BROWSE[BROWSE.index('uid="back-import"'):][:400]
    check("the 📕 Import finished tattoo row says Quick or detailed first and ends on time", "Quick or detailed" in row and "→ time" in row and 'arg="xact:crmimport"' in row, row)

    # ── 6. the customer picker's new-name road ─────────────────────────────
    xact._choose_customer = ORIG_CHOOSE_CUSTOMER
    check("_choose_customer(contact=True) is the default - every other caller unchanged", inspect.signature(ORIG_CHOOSE_CUSTOMER).parameters["contact"].default is True)
    PICK = ["🆕 New customer"]
    xact._choose = lambda prompt, options, title="TickAL", default=None: (LOG.append(("choose", prompt, options[0])) or PICK[0])
    xact._ask_contact_chain = lambda name: (LOG.append(("contact", name)) or ["", "", "1990-05-05", ""])
    cr.records_notes = lambda tag=None: []
    cr.create_customer = lambda name, *f, **kw: (LOG.append(("create", name, f)) or dict(CUST, title=f"👤 {name}"))
    log = imp(["Mira", "Fox", "450", "", "2026-11-14", ""])
    check("quick + 🆕 New customer: the name is asked, the contact chain is NOT", ("create", "Mira", ()) in log and not any(x[0] == "contact" for x in log) and any(x[1] == "New customer - name?" for x in asks(log)), log)
    check("quick + 🆕: the import goes on with the bare customer", ("entry", "2026-11-14", "S1", "450", 50.0, "Backlog import.") in log and ("finish", "lb1", "2026-11-14") in log, log)
    log = imp(["Mira", "Fox", "450", "", "1", "2026-11-14", ""], mode="Detailed")
    check("detailed + 🆕: the contact chain runs and its fields land on the card", ("contact", "Mira") in log and ("create", "Mira", ("", "", "1990-05-05", "")) in log, log)
    log = imp([""])
    check("quick + 🆕: an empty name cancels", says(log) == ["Cancelled"] and not any(x[0] in ("create", "entry") for x in log), log)
    PICK[0] = None
    log = imp(["Fox"])
    check("Esc on the customer list cancels", says(log) == ["Cancelled"] and not any(x[0] in ("create", "entry") for x in log), log)
    PICK[0] = "🆕 New customer"
    xact._choose_customer = lambda prompt, contact=True: (LOG.append(("customer", prompt, contact)) or CUST)

    # ── 7. content_dest(preset="-") writes ➖ without the picker ───────────
    xact.content_dest = ORIG_CONTENT_DEST
    LB = ("Started 2026-11-14 · Finished 2026-11-14\n\n## Sessions\n\n"
          "### 2026-11-14 · S1 · · 450\nBacklog import.\n\n## Notes\n")
    LIVE = {"id": "lb1", "projectId": REC, "title": "🏛️ Ana • Fox",
            "content": LB, "tags": [areas.ARCHIVE_TAG]}

    class _API:
        def __init__(self):
            self.writes = []

        def update_task(self, tid, pid, current=None, **f):
            self.writes.append((tid, pid, f.get("content")))
            return dict(LIVE, **f)

    api = _API()
    cr._api = lambda: api
    cr.get_note = lambda tid, hint=None: dict(LIVE)
    cr._fresher_content = lambda tid, live: live
    xact._record_by_id = lambda tid: dict(LIVE)
    xact._patch_content_cache = lambda tid, content: LOG.append(("cache", tid))
    xact._content_task_for = lambda tid: None

    def boom(*a, **k):
        raise AssertionError("the picker must not open under a preset")
    xact._choose = boom
    LOG.clear()
    xact.content_dest("lb1", mandatory=True, preset="-")
    check("preset '-': the header gets 🎬 ➖, the picker never opens", api.writes and cr.content_dest_of(api.writes[-1][2]) == "-" and api.writes[-1][:2] == ("lb1", REC), api.writes)
    check("preset '-': the cache patched, the ➖ toast", ("cache", "lb1") in LOG and says(LOG) == ["🎬 ➖ set · CRM only"], LOG)
    api.writes.clear(); LOG.clear()
    xact._choose = lambda prompt, options, title="TickAL", default=None: None
    xact.content_dest("lb1", mandatory=True)
    check("no preset, Esc at birth: the SAME ➖ write (quick = what Esc would do)", api.writes and cr.content_dest_of(api.writes[-1][2]) == "-" and says(LOG) == ["🎬 ➖ set · CRM only"], (api.writes, LOG))
    api.writes.clear(); LOG.clear()
    xact.content_dest("lb1", mandatory=False)
    check("no preset, Esc off-birth: cancelled, nothing written", not api.writes and says(LOG) == ["Cancelled"], (api.writes, LOG))

    # ── 8. the finished calendar task itself ───────────────────────────────
    xact._import_calendar_task = ORIG_CAL

    class _CalAPI:
        def __init__(self, fail=None):
            self.calls, self.fail = [], fail

        def create_task(self, **kw):
            self.calls.append(("create", kw))
            if self.fail == "create":
                raise RuntimeError("boom")
            return {"id": "t1", "projectId": kw["project_id"], "title": kw["title"],
                    "startDate": kw["start_date"], "dueDate": kw["due_date"],
                    "tags": kw.get("tags"), "timeZone": kw.get("time_zone"), "status": 0}

        def complete_task(self, pid, tid, task_data=None):
            self.calls.append(("complete", pid, tid))
            return True

    cal = _CalAPI()
    cr._api = lambda: cal
    BACK = []
    xact._backdate_completion = lambda pid, tid, stamp: (BACK.append((pid, tid, stamp)) or True)
    REC_DONE = []
    dispatch.record_completed = lambda snap: REC_DONE.append(snap)
    zone = du.local_zone()
    def utc(y, mo, d, h, mi, ms=False):
        return datetime(y, mo, d, h, mi, tzinfo=zone).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S" + (".000+0000" if ms else "+0000"))
    lb = {"id": "lb1", "projectId": REC, "title": "🎨 Ana • Fox", "content": ""}
    chip = xact._import_calendar_task(lb, 1, "2026-11-14", ((11, 0), (19, 0)))
    c = dict(cal.calls[0][1])
    check("the task is minted in the CRM list in the booking shape: <logbook link> S1, the session tag", c["project_id"] == CRM and c["title"] == f"{cr.task_link(REC, 'lb1', '🎨 Ana • Fox')} S1" and c["tags"] == [areas.SESSION_TAG], c)
    check("…a title every reader knows: is_session_task, the link to lb1, marker S1", cr.is_session_task(c["title"]) and cr.parse_first_link(c["title"])[2] == "lb1" and cr.title_marker(c["title"]) == "S1", c["title"])
    check("start → due = the span on that day in the Mac's zone, the zone on the task", c["start_date"] == utc(2026, 11, 14, 11, 0) and c["due_date"] == utc(2026, 11, 14, 19, 0) and c["time_zone"] == getattr(zone, "key", None), c)
    check("created, then completed (v1), then the stamp backdated to the span's end (v2)", [x[0] for x in cal.calls] == ["create", "complete"] and cal.calls[1][1:] == (CRM, "t1") and BACK == [(CRM, "t1", utc(2026, 11, 14, 19, 0, ms=True))], (cal.calls, BACK))
    check("the completed pool gets the row at once, status 2, the backdated stamp, the CRM list", REC_DONE and REC_DONE[-1]["id"] == "t1" and REC_DONE[-1]["status"] == 2 and REC_DONE[-1]["completedTime"] == utc(2026, 11, 14, 19, 0, ms=True) and REC_DONE[-1]["_projectId"] == CRM, REC_DONE)
    check("the chip names the day and the hours", chip == " · 📅 14 Nov 11:00-19:00 ✅", chip)
    cal.calls.clear(); BACK.clear(); REC_DONE.clear()
    xact._import_calendar_task(lb, 1, "2026-11-14", ((11, 0), (19, 0)), charged="450€", percent=60)
    c = dict(cal.calls[0][1])
    check("HIS CUT of the import's total rides the title: [[270]] of 450 at 60 (Vex 2026-12-03: 'I meant my cut'), the shape still a session task", c["title"] == f"{cr.task_link(REC, 'lb1', '🎨 Ana • Fox')} S1 [[270]]" and cr.is_session_task(c["title"]) and cr.title_marker(c["title"]) == "S1" and cr.title_amount(c["title"]) == "270", c["title"])
    cal.calls.clear(); BACK.clear(); REC_DONE.clear()
    xact._import_calendar_task(lb, 1, "2026-11-14", ((11, 0), (19, 0)), charged="450€", percent=None)
    c = dict(cal.calls[0][1])
    check("the cut off (no percentage): the whole total is his, [[450]]", c["title"] == f"{cr.task_link(REC, 'lb1', '🎨 Ana • Fox')} S1 [[450]]", c["title"])
    cal.calls.clear(); BACK.clear(); REC_DONE.clear()
    xact._import_calendar_task(lb, 1, "2026-11-14", ((11, 0), (19, 0)), charged="gift")
    c = dict(cal.calls[0][1])
    check("a gift import: no amount tail", c["title"] == f"{cr.task_link(REC, 'lb1', '🎨 Ana • Fox')} S1", c["title"])
    cal.calls.clear(); BACK.clear(); REC_DONE.clear()
    chip = xact._import_calendar_task(lb, 3, None, ((14, 30), (14, 30)))
    today = datetime.now().date()
    c = dict(cal.calls[0][1])
    check("no date = today; a point span = start == due; S3 for a 3-session import", c["title"].endswith(" S3") and c["start_date"] == c["due_date"] == utc(today.year, today.month, today.day, 14, 30) and chip == f" · 📅 {today.strftime('%-d %b')} 14:30 ✅", (c, chip))
    xact._backdate_completion = lambda pid, tid, stamp: False
    cal.calls.clear(); REC_DONE.clear()
    chip = xact._import_calendar_task(lb, 1, "2026-11-14", ((11, 0), (19, 0)))
    check("no v2 backdate: the task is still completed, the chip says so, the pool row is stamped now", [x[0] for x in cal.calls] == ["create", "complete"] and chip.endswith("✅ (stamped today)") and REC_DONE[-1]["completedTime"][:10] == datetime.now(timezone.utc).strftime("%Y-%m-%d"), (chip, REC_DONE))
    cr._api = lambda: _CalAPI(fail="create")
    chip = xact._import_calendar_task(lb, 1, "2026-11-14", ((11, 0), (19, 0)))
    check("a failed create is a chip, never a raise (the entry is already written)", chip == " · 📅 task failed: RuntimeError: boom", chip)
    saved = areas.CRM_ID
    areas.CRM_ID = ""
    chip = xact._import_calendar_task(lb, 1, "2026-11-14", ((11, 0), (19, 0)))
    areas.CRM_ID = saved
    check("no CRM list configured: an honest chip, no write", chip == " · 📅 no CRM list set", chip)

    # ── 9. the v2 backdate ─────────────────────────────────────────────────
    xact._backdate_completion = ORIG_BACKDATE
    V2 = {"token": "tok", "updates": []}

    class _V2:
        def __init__(self):
            self.token = V2["token"]

        def update_tasks(self, tasks, fresh=None):
            V2["updates"].append(tasks)
            return True

    sys.modules["api_v2"] = types.SimpleNamespace(TickTickV2=_V2)
    LIVE_T = {"id": "t1", "projectId": CRM, "title": "x S1", "status": 2, "completedTime": "2026-12-03T10:00:00.000+0000"}
    xact._api = lambda: types.SimpleNamespace(get_task=lambda pid, tid: dict(LIVE_T))
    ok = xact._backdate_completion(CRM, "t1", "2026-11-14T18:00:00.000+0000")
    check("backdate: the live read with status 2 and the stamp goes through the v2 batch update", ok is True and V2["updates"] == [[dict(LIVE_T, status=2, completedTime="2026-11-14T18:00:00.000+0000")]], V2["updates"])
    V2["token"] = ""; V2["updates"].clear()
    check("backdate without a v2 token: False, no write", xact._backdate_completion(CRM, "t1", "2026-11-14T18:00:00.000+0000") is False and V2["updates"] == [])
    V2["token"] = "tok"
    xact._api = lambda: types.SimpleNamespace(get_task=lambda pid, tid: (_ for _ in ()).throw(RuntimeError("down")))
    check("backdate when the live read fails: False, never a raise", xact._backdate_completion(CRM, "t1", "2026-11-14T18:00:00.000+0000") is False and V2["updates"] == [])

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        sys.exit(1)
