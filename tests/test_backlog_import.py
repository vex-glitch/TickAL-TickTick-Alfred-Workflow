#!/usr/bin/env python3
"""📕 Backlog import opens on Quick or Detailed (Vex 2026-12-02: "can we make
it as a first prompt that it asks me 'quick entry' or 'detailed'. When I
choose quick, it skips contacts and everything else but customer, project
name, date, charged and percentage. It assumes tattoo is finished as well").
Quick = customer (a 🆕 name created bare, no contact chain) → tattoo → total
→ 🫵 percentage (priced only) → date; finished, S1 and 🎬 ➖ assumed and
written. Detailed = the whole chain as it was. Pure: every dialog faked, a
fake api under the ➖ write, no network.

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

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.path.insert(0, os.path.join(ROOT, "Scripts"))
    os.environ["crm_records_list_id"] = "6a4e50e9842a1194a7c681e1"
    os.environ["crm_list_id"] = "69fed9d51fe6d10d8510bf15"
    os.environ["crm_records_tags"] = "🗂️Customer, 🗂️Logbook, 🗂️Lead, 🗂️Archive"
    os.environ.pop("crm_cut", None)                 # the global default: 50

    import areas                        # noqa: E402
    import crm_records as cr            # noqa: E402
    import xact                         # noqa: E402

    REC = "6a4e50e9842a1194a7c681e1"
    FAILS, COUNT = [], [0]

    def check(name, cond, detail=""):
        COUNT[0] += 1
        if cond:
            print(f"  ok   {name}")
        else:
            FAILS.append(name)
            print(f"  FAIL {name}" + (f"\n       {detail}" if detail != "" else ""))

    ORIG_CHOOSE_CUSTOMER = xact._choose_customer
    ORIG_CONTENT_DEST = xact.content_dest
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
    cr.customer_display = lambda c: "Ana"
    cr.create_logbook = lambda cust, tattoo, started=None, **kw: {"id": "lb1", "title": f"🎨 Ana • {tattoo}", "content": ""}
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

    # ── 1. the first prompt ────────────────────────────────────────────────
    log = imp(["Fox", "450", "", "2026-11-14"])
    d = dialogs(log)
    check("the FIRST thing asked is quick or detailed, before the customer", log[0][0] == "dialog" and "quick or detailed" in log[0][1], log[:2])
    check("buttons Cancel · Detailed · Quick, Quick the default", d[0][2] == ("Cancel", "Detailed", "Quick") and d[0][3] == "Quick", d)
    check("quick: that is the ONLY dialog (no state question)", len(d) == 1, d)
    check("the prompt names what quick assumes", all(w in xact._IMPORT_MODE_PROMPT for w in ("finished", "1 session", "🎬", "contact", "Detailed: every question")), xact._IMPORT_MODE_PROMPT)

    # ── 2. quick: the five answers, the assumptions ────────────────────────
    a = asks(log)
    check("quick: customer picked WITHOUT the contact chain", ("customer", "Backlog tattoo - which customer?", False) in log, log)
    check("quick: tattoo → total → 🫵 percentage → date, nothing else", [x[1][:14] for x in a] == ["Ana - tattoo /", "Total paid? (O", "What is your p", "When was it? D"], a)
    check("quick: no sessions question", not any("How many sessions" in x[1] for x in a), a)
    check("quick: the percentage prefilled with the global 50", a[2][2] == "50", a)
    check("quick: S1 on the typed date with the percentage, the usual text", ("entry", "2026-11-14", "S1", "450", 50.0, "Backlog import.") in log, log)
    check("quick: finished on that date", ("finish", "lb1", "2026-11-14") in log, log)
    check("quick: 🎬 ➖ written explicitly, no picker (born classified)", ("dest", "lb1", True, "-") in log, log)
    check("quick: archive FIRST, the 🎬 write after (Eagle skeleton under Archive/)", log.index(("finish", "lb1", "2026-11-14")) < log.index(("dest", "lb1", True, "-")), log)
    check("quick: the Eagle archive safety net still runs", ("eagle", "lb1") in log, log)
    check("quick: the toast says quick · 1 session · archived · 🎬 ➖", says(log)[-1] == "📕 🎨 Ana • Fox imported · quick · 1 session · archived · 🎬 ➖", says(log))

    log = imp(["Gift", "gift", "2026-11-14"])
    check("quick + gift: no percentage question, the entry carries none", len(asks(log)) == 3 and ("entry", "2026-11-14", "S1", "gift", None, "Backlog import.") in log, log)
    log = imp(["Fox", "", "2026-11-14"])
    check("quick + skipped price: no percentage question", len(asks(log)) == 3 and ("entry", "2026-11-14", "S1", "", None, "Backlog import.") in log, log)
    log = imp(["Fox", "300", "60", "2024"])
    check("quick: a bare year = Jan 1, a typed percentage lands", ("entry", "2024-01-01", "S1", "300", 60.0, "Backlog import.") in log and ("finish", "lb1", "2024-01-01") in log, log)
    log = imp(["Fox", "300", "", ""])
    check("quick: OK on the date = today (None through), still finished", ("entry", None, "S1", "300", 50.0, "Backlog import.") in log and ("finish", "lb1", None) in log, log)

    # ── 3. cancels ─────────────────────────────────────────────────────────
    log = imp(["Fox"], mode="")
    check("Cancel on the first prompt: nothing asked, nothing created", says(log) == ["Cancelled"] and not asks(log) and not any(x[0] in ("customer", "entry", "finish", "dest") for x in log), log)
    log = imp(["Fox", "300", "", None])
    check("quick: Esc on the date cancels, nothing created", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "finish", "dest") for x in log), log)
    log = imp(["Fox", None])
    check("quick: Esc on the total cancels", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "finish", "dest") for x in log), log)
    log = imp([""])
    check("quick: an empty tattoo name cancels", says(log) == ["Cancelled"] and not any(x[0] in ("entry", "finish", "dest") for x in log), log)

    # ── 4. detailed: the whole chain as it was ─────────────────────────────
    log = imp(["Fox", "450", "", "2", "2026-11-14"], mode="Detailed")
    a = asks(log)
    check("detailed: customer picked WITH the contact chain", ("customer", "Backlog tattoo - which customer?", True) in log, log)
    check("detailed: tattoo → total → 🫵 → sessions → date", [x[1][:14] for x in a] == ["Ana - tattoo /", "Total paid? (O", "What is your p", "How many sessi", "When was it? D"], a)
    check("detailed: the state dialog after the date", [x[1] for x in dialogs(log)] == ["📕 Backlog tattoo - quick or detailed?", "Tattoo state?"], dialogs(log))
    check("detailed: S2 on the date, finished, the 🎬 PICKER (no preset)", ("entry", "2026-11-14", "S2", "450", 50.0, "Backlog import.") in log and ("finish", "lb1", "2026-11-14") in log and ("dest", "lb1", True, "") in log, log)
    check("detailed: the toast as before, no quick word", says(log)[-1] == "📕 🎨 Ana • Fox imported · 2 sessions · archived", says(log))
    log = imp(["Fox", "450", "", "1", "2026-11-14"], mode="Detailed", state="Still active")
    check("detailed + still active: no finish, no Eagle archive, open logbook toast", not any(x[0] in ("finish", "eagle") for x in log) and says(log)[-1] == "📕 🎨 Ana • Fox imported · 1 session" and ("dest", "lb1", True, "") in log, log)
    log = imp(["Fox", "450", "", "1", "2026-11-14"], mode="Detailed", state="")
    check("detailed: Esc on the state cancels, nothing created", "Cancelled · nothing created" in says(log) and not any(x[0] in ("entry", "finish", "dest") for x in log), log)

    # ── 5. the mode as the verb's argument skips the dialog ────────────────
    log = imp(["Fox", "450", "", "2026-11-14"], mode="Detailed", arg="quick")
    check("xact:crmimport:quick asks no mode dialog and runs the quick road", not dialogs(log) and ("customer", "Backlog tattoo - which customer?", False) in log and ("dest", "lb1", True, "-") in log, log)
    log = imp(["Fox", "450", "", "1", "2026-11-14"], mode="Quick", arg="DETAILED")
    check("xact:crmimport:detailed (any case) runs the detailed road, state asked", [x[1] for x in dialogs(log)] == ["Tattoo state?"] and ("customer", "Backlog tattoo - which customer?", True) in log, log)
    log = imp(["Fox", "450", "", "2026-11-14"], mode="Quick", arg="whatever")
    check("an unknown argument asks, as the bare verb does", dialogs(log) and "quick or detailed" in dialogs(log)[0][1], dialogs(log))
    SRC = open(os.path.join(ROOT, "Scripts", "xact.py"), encoding="utf-8").read()
    MAIN = SRC[SRC.index("\ndef main():"):]
    check("main() hands the verb's rest to crmimport", re.search(r'elif verb == "crmimport":\n\s+crmimport\(rest\)', MAIN) is not None)
    BROWSE = open(os.path.join(ROOT, "Scripts", "browse.py"), encoding="utf-8").read()
    row = BROWSE[BROWSE.index('uid="back-import"'):][:400]
    check("the 📕 Import finished tattoo row says Quick or detailed first", "Quick or detailed" in row and 'arg="xact:crmimport"' in row, row)

    # ── 6. the customer picker's new-name road ─────────────────────────────
    xact._choose_customer = ORIG_CHOOSE_CUSTOMER
    check("_choose_customer(contact=True) is the default - every other caller unchanged", inspect.signature(ORIG_CHOOSE_CUSTOMER).parameters["contact"].default is True)
    PICK = ["🆕 New customer"]
    xact._choose = lambda prompt, options, title="TickAL", default=None: (LOG.append(("choose", prompt, options[0])) or PICK[0])
    xact._ask_contact_chain = lambda name: (LOG.append(("contact", name)) or ["", "", "1990-05-05", ""])
    cr.records_notes = lambda tag=None: []
    cr.create_customer = lambda name, *f, **kw: (LOG.append(("create", name, f)) or dict(CUST, title=f"👤 {name}"))
    log = imp(["Mira", "Fox", "450", "", "2026-11-14"])
    check("quick + 🆕 New customer: the name is asked, the contact chain is NOT", ("create", "Mira", ()) in log and not any(x[0] == "contact" for x in log) and any(x[1] == "New customer - name?" for x in asks(log)), log)
    check("quick + 🆕: the import goes on with the bare customer", ("entry", "2026-11-14", "S1", "450", 50.0, "Backlog import.") in log and ("finish", "lb1", "2026-11-14") in log, log)
    log = imp(["Mira", "Fox", "450", "", "1", "2026-11-14"], mode="Detailed")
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

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        sys.exit(1)
