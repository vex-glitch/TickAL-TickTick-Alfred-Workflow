#!/usr/bin/env python3
"""➕ New tattoo opens on Quick or Detailed (Vex 2026-12-03: "the same way
we did quick entry for backfill do the same for regular new tattoo entry").
Asked first, right after the customer is picked (or before a 🆕 name).
Quick = customer (a new name created bare) → tattoo name → the Add window
for S1, with no quote, no deposit, no forecast question, 🎬 ➖ written
without the picker. Detailed = the whole chain as it was. A consultation
asks nothing and runs the whole chain. Pure: every dialog faked, no network.

    python3 tests/test_crmnew_quick.py
"""
if __name__ != "__main__":      # imported by unittest: tests/harness.py
    import harness
    load_tests = harness.script_suite(__file__)
else:
    import os
    import sys
    import tempfile

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.path.insert(0, os.path.join(ROOT, "Scripts"))
    TMP = tempfile.mkdtemp(prefix="tickal-newq-")
    os.environ["HOME"] = TMP                       # run files, never Vex's
    os.environ["crm_records_list_id"] = "6a4e50e9842a1194a7c681e1"
    os.environ["crm_list_id"] = "69fed9d51fe6d10d8510bf15"
    os.environ["crm_records_tags"] = "🗂️Customer, 🗂️Logbook, 🗂️Lead, 🗂️Archive"
    import cache as cache_store                    # noqa: E402
    cache_store.CACHE_DIR = os.path.join(TMP, "cache")
    os.makedirs(cache_store.CACHE_DIR)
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

    LOG, ANS, MODE = [], [], ["Quick"]
    CUST = {"id": "c1", "projectId": REC, "title": "👤 Ana", "tags": [areas.CUSTOMER_TAG], "content": ""}

    def fake_dialog(prompt, buttons, default, giveup=None):
        LOG.append(("dialog", prompt.split("\n")[0], tuple(buttons), default))
        return MODE[0] if "quick or detailed" in prompt else default

    xact._records_ready = lambda: True
    xact._crm_say = lambda msg: LOG.append(("say", msg))
    xact._ask = lambda prompt, **kw: (LOG.append(("ask", prompt)) or ANS.pop(0))
    xact._dialog = fake_dialog
    xact._choose = lambda prompt, options, title="TickAL", default=None: (LOG.append(("choose", prompt)) or options[0])
    xact._record_by_id = lambda tid: dict(CUST) if tid == "c1" else None
    xact._ask_contact_chain = lambda name: (LOG.append(("contact", name)) or ["", "", "", ""])
    xact.content_dest = lambda tid, mandatory=False, back="", preset="": LOG.append(("dest", tid, mandatory, preset))
    xact._crmnew_photos_catch = lambda lb: LOG.append(("photos", lb["id"]))
    xact._run_trigger = lambda name, arg="": LOG.append(("trigger", name, arg))
    cr.convert_lead = lambda c: c
    cr.customer_display = lambda c: "Ana"
    cr.records_notes = lambda tag=None: []
    cr.next_snum = lambda content, tid, include_tasks=True: 1
    cr.create_customer = lambda name, *f, **kw: (LOG.append(("create", name, f)) or dict(CUST, title=f"👤 {name}"))
    cr.create_logbook = lambda cust, tattoo, started=None, quoted="", prep=False, **kw: (LOG.append(("logbook", tattoo, quoted, prep)) or {"id": "lb1", "projectId": REC, "title": f"🎨 Ana • {tattoo}", "content": ""})
    cr.append_session = lambda pid, tid, marker, duration="", charged="", text="", when=None, cut=None: (LOG.append(("entry", marker, charged, text)) or ("", "", 0, ""))

    def run(fn, arg, answers, mode="Quick"):
        LOG.clear(); ANS[:] = list(answers); MODE[0] = mode
        fn(arg)
        return list(LOG)

    def asks(log):
        return [x[1] for x in log if x[0] == "ask"]

    def says(log):
        return [x[1] for x in log if x[0] == "say"]

    def trig(log):
        return [x for x in log if x[0] == "trigger"]

    # ── 1. an existing customer, picked: the fork is the FIRST dialog ─────
    log = run(xact.crmnew_go, "tattoo:c1", ["Fox"])
    d = [x for x in log if x[0] == "dialog"]
    check("the first dialog after the pick is quick or detailed, Cancel · Detailed · Quick, Quick default", log[0][0] == "dialog" and "quick or detailed" in log[0][1] and d[0][2] == ("Cancel", "Detailed", "Quick") and d[0][3] == "Quick", log[:2])
    check("the prompt names what quick skips", all(w in xact._NEWTATTOO_MODE_PROMPT for w in ("contact", "quote", "deposit", "forecast", "🎬", "Detailed: every question")), xact._NEWTATTOO_MODE_PROMPT)
    check("quick: the tattoo name is the ONLY question", asks(log) == ["Ana - tattoo / project name?"], asks(log))
    check("quick: the logbook is born without a quote, no deposit entry, 🎬 ➖ written without the picker", ("logbook", "Fox", "", False) in log and not any(x[0] == "entry" for x in log) and ("dest", "lb1", True, "-") in log, log)
    check("quick: the Photos catch still runs (a selection is his act)", ("photos", "lb1") in log, log)
    check("quick: the Add window opens prefilled for S1 with NO forecast tail, the toast says quick", trig(log) and trig(log)[-1][1] == "Add" and trig(log)[-1][2].endswith("[[🎨 Ana • Fox]] S1 *") and says(log)[-1] == "🗂️ Logbook ready · schedule S1 · quick", (trig(log), says(log)))

    log = run(xact.crmnew_go, "tattoo:c1", ["Fox", "800", "200", "250"], mode="Detailed")
    check("detailed: tattoo → quote → deposit → forecast, as before", asks(log) == ["Ana - tattoo / project name?", "Fox - quoted price? (OK or Esc skips)", "Deposit taken? (OK or Esc skips)", "S1 forecast? (expected price · OK skips)"], asks(log))
    check("detailed: the quote on the logbook, the deposit entry, the 🎬 PICKER, the forecast tail", ("logbook", "Fox", "800", False) in log and ("entry", "payment", "200", "Deposit.") in log and ("dest", "lb1", True, "") in log and trig(log)[-1][2].endswith("[[🎨 Ana • Fox]] S1 - 250 *") and says(log)[-1] == "🗂️ Logbook ready · schedule S1", (log, trig(log)))
    log = run(xact.crmnew_go, "tattoo:c1", [], mode="")
    check("Cancel on the fork: nothing asked, nothing made", says(log) == ["Cancelled"] and not asks(log) and not any(x[0] in ("logbook", "trigger") for x in log), log)

    # ── 2. a consultation asks no such thing ──────────────────────────────
    log = run(xact.crmnew_go, "consult:c1", ["Chest piece", "", "", ""])
    check("a consultation: no fork dialog, the whole chain", not [x for x in log if x[0] == "dialog" and "quick" in x[1]] and ("logbook", "Chest piece", "", True) in log and trig(log)[-1][2].endswith("[[🎨 Ana • Chest piece]] Consult *"), log)

    # ── 3. a 🆕 customer: the fork before the name, quick = no contact chain
    log = run(xact.crmnew_newcust, "tattoo", ["Mira", "Fox"])
    check("🆕 + quick: the fork comes BEFORE the name, the name and the tattoo are the questions", log[0][0] == "dialog" and "quick or detailed" in log[0][1] and asks(log) == ["New customer - name?", "Ana - tattoo / project name?"], (log[:3], asks(log)))
    check("🆕 + quick: the customer is created bare, no contact chain", ("create", "Mira", ()) in log and not any(x[0] == "contact" for x in log), log)
    log = run(xact.crmnew_newcust, "tattoo", ["Mira", "Fox", "", "", ""], mode="Detailed")
    check("🆕 + detailed: the contact chain runs, every question as before", ("contact", "Mira") in log and ("create", "Mira", ("", "", "", "")) in log and "Fox - quoted price? (OK or Esc skips)" in asks(log), log)
    log = run(xact.crmnew_newcust, "tattoo", [""])
    check("🆕 + quick: an empty name cancels", says(log) == ["Cancelled"] and not any(x[0] in ("create", "logbook") for x in log), log)
    log = run(xact.crmnew_newcust, "consult", ["Mira", "Chest", "", "", ""])
    check("🆕 for a consultation: no fork, the contact chain as before", not [x for x in log if x[0] == "dialog" and "quick" in x[1]] and ("contact", "Mira") in log, log)

    # ── 4. the which-logbook question stays in quick (a disambiguation) ───
    cr.records_notes = lambda tag=None: [{"id": "lbX", "title": "🎨 Ana • Old", "content": f"👤 [👤 Ana](https://ticktick.com/webapp/#p/{REC}/tasks/c1) · Started 2026-01-01 · Finished -\n\n## Sessions\n\n## Notes\n", "tags": [areas.LOGBOOK_TAG]}]
    log = run(xact.crmnew_go, "tattoo:c1", ["Fox"])
    check("quick with an existing logbook: 'which logbook?' is still asked (🆕 first), then the name", [x for x in log if x[0] == "choose"] == [("choose", "Ana - which logbook?")] and asks(log) == ["Ana - tattoo / project name?"], log)

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        sys.exit(1)
