#!/usr/bin/env python3
"""💶 Adjust amount (Vex 2026-12-03: "If I enter the amount on the
tattoo/session wrong, there is no way to recover that. I should be able to
do that. When on that session row in money, one of the options along
photos, folders and what we have should be adjust amount"). The money
screens' session rows name their entry (entry_date + entry_marker beside
the logbook's variables), the logbook's ⌘ menu then offers 💶 Adjust amount
first, and xact.crmamount rewrites that ONE entry's charged segment with
Paid and the customer bullet recomputed. Pure: fixture notes, fake api, a
fake ledger under the screens, no network.

    python3 tests/test_adjust_amount.py
"""
if __name__ != "__main__":      # imported by unittest: tests/harness.py
    import harness
    load_tests = harness.script_suite(__file__)
else:
    import io
    import json
    import os
    import re
    import sys
    import tempfile
    from contextlib import redirect_stdout

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.path.insert(0, os.path.join(ROOT, "Scripts"))
    TMP = tempfile.mkdtemp(prefix="tickal-amount-")
    os.environ["HOME"] = TMP                       # run files, never Vex's
    os.environ["crm_records_list_id"] = "6a4e50e9842a1194a7c681e1"
    os.environ["crm_list_id"] = "69fed9d51fe6d10d8510bf15"
    os.environ["crm_records_tags"] = "🗂️Customer, 🗂️Logbook, 🗂️Lead, 🗂️Archive"
    os.environ.pop("crm_cut", None)

    import cache as cache_store                    # noqa: E402
    cache_store.CACHE_DIR = os.path.join(TMP, "cache")
    os.makedirs(cache_store.CACHE_DIR)
    import areas                        # noqa: E402
    import crm_records as cr            # noqa: E402
    import browse                       # noqa: E402

    REC = "6a4e50e9842a1194a7c681e1"
    FAILS, COUNT = [], [0]

    def check(name, cond, detail=""):
        COUNT[0] += 1
        if cond:
            print(f"  ok   {name}")
        else:
            FAILS.append(name)
            print(f"  FAIL {name}" + (f"\n       {detail}" if detail != "" else ""))

    H1 = "### 2026-11-14 · S1 · 2h · 450"
    H2 = "### 2026-11-21 · S2 · 3h · 600€ · 🫵 60%"
    H3 = "### 2026-11-21 · payment · - · 100€"
    H4 = "### 2026-11-21 · payment · - · 50€"
    LB = (f"👤 [👤 Ana](https://ticktick.com/webapp/#p/{REC}/tasks/c1) · Started 2026-11-14 · Finished -\n"
          "Paid: 1200€ · 2 sessions\n\n## Sessions\n\n"
          f"{H1}\nLines.\n\n{H2}\nShading.\n\n{H3}\nDeposit.\n\n{H4}\nRest.\n\n## Notes\n")

    # ── 1. the addressers ─────────────────────────────────────────────────
    check("entry_segs splits a header the way _entries does", cr.entry_segs(H2) == ["2026-11-21", "S2", "3h", "600€", "🫵 60%"], cr.entry_segs(H2))
    check("entry_matches: one session by date + marker, the FULL line", cr.entry_matches(LB, "2026-11-14", "S1") == [H1] and cr.entry_matches(LB, "2026-11-21", "S2") == [H2])
    check("entry_matches: two payments on one day are two", cr.entry_matches(LB, "2026-11-21", "payment") == [H3, H4])
    check("entry_matches: nothing for a wrong date, marker or empty content", cr.entry_matches(LB, "2026-11-15", "S1") == [] and cr.entry_matches(LB, "2026-11-14", "S2") == [] and cr.entry_matches("", "2026-11-14", "S1") == [])

    # ── 2. recharge_seg: what he types over the old figure ────────────────
    R = cr.recharge_seg
    check("a bare figure over a bare old stays bare", R("450", "500") == "500" and R("-", "500") == "500" and R("", "500") == "500")
    check("a bare figure takes the old symbol and side", R("600€", "650") == "650€" and R("$600", "650") == "$650" and R("600 €", "650") == "650€")
    check("a figure with its own symbol goes as typed", R("600€", "$700") == "$700" and R("450", "300€") == "300€")
    check("a minus is a refund, decimals read", R("600€", "-100") == "-100€" and R("450", "62,5") == "62,5")
    check("a gratis word makes the session gratis", R("600€", "gift") == "gift" and R("450", "free") == "free")
    check("not an amount: None", R("450", "abc") is None and R("450", "") is None and R("450", None) is None and R("450", "€") is None)

    # ── 3. set_entry_charged: one segment, Paid recomputed ────────────────
    res = cr.set_entry_charged(LB, H1, "500")
    check("set_entry_charged rewrites the 4th segment of THAT line, returns the old", res is not None and "### 2026-11-14 · S1 · 2h · 500\nLines." in res[0] and res[1] == "450" and H2 in res[0] and H3 in res[0], res and res[0][:300])
    check("…and recomputes Paid from the entries", res is not None and cr.paid_summary(res[0]).startswith("1250€") and "Paid: 1250€" in res[0], res and cr.paid_summary(res[0]))
    res2 = cr.set_entry_charged(LB, H2, "650")
    check("the 🫵 percentage segment survives the rewrite", res2 is not None and "### 2026-11-21 · S2 · 3h · 650 · 🫵 60%" in res2[0] and res2[1] == "600€", res2 and res2[0][:300])
    res3 = cr.set_entry_charged(LB, H3, "120€")
    check("two payments on one day: only the named line changes", res3 is not None and "### 2026-11-21 · payment · - · 120€\nDeposit." in res3[0] and H4 in res3[0], res3 and res3[0][:400])
    short = LB.replace(H1, "### 2026-11-14 · S1")
    res4 = cr.set_entry_charged(short, "### 2026-11-14 · S1", "450")
    check("a header short of four segments grows the slot", res4 is not None and "### 2026-11-14 · S1 · - · 450" in res4[0] and res4[1] == "-", res4 and res4[0][:200])
    check("a header that is gone: None (stale screen)", cr.set_entry_charged(LB, "### 2026-11-14 · S1 · 2h · 999", "500") is None and cr.set_entry_charged(LB, "", "500") is None)
    trap = LB.replace(H1, "### 2026-11-14 · S1 · 2h · 450 · 🫵 50%\nLong.\n\n### 2026-11-14 · S1 · 2h · 450")
    res5 = cr.set_entry_charged(trap, "### 2026-11-14 · S1 · 2h · 450", "500")
    check("a header that is a prefix of a longer one never touches the long one", res5 is not None and "### 2026-11-14 · S1 · 2h · 450 · 🫵 50%\nLong." in res5[0] and "### 2026-11-14 · S1 · 2h · 500" in res5[0], res5 and res5[0][:400])

    # ── 4. the verb ───────────────────────────────────────────────────────
    import xact                         # noqa: E402
    LOG, ANS, PICK = [], [], [None]
    LIVE = {"id": "lb1", "projectId": REC, "title": "🎨 Ana • Fox", "content": LB, "tags": [areas.LOGBOOK_TAG]}

    class _API:
        def __init__(self):
            self.writes = []

        def update_task(self, tid, pid, current=None, **f):
            self.writes.append((tid, pid, current is LIVE_OBJ[0], f.get("content")))
            return dict(current or {}, **f)

    LIVE_OBJ = [None]
    api = _API()
    xact._records_ready = lambda: True
    xact._crm_say = lambda msg: LOG.append(("say", msg))
    xact._ask = lambda prompt, **kw: (LOG.append(("ask", prompt, kw.get("default"))) or ANS.pop(0))
    xact._choose = lambda prompt, options, title="TickAL", default=None: (LOG.append(("choose", prompt, list(options))) or PICK[0])
    cr._api = lambda: api
    cr._fresher_content = lambda tid, live: live
    cr._patch_cache = lambda tid, **f: LOG.append(("cache", tid, f.get("content")))
    cr.sync_customer_bullet = lambda lb: LOG.append(("bullet", lb["id"], lb["content"]))

    def live_note(tid, hint=None):
        LIVE_OBJ[0] = dict(LIVE)
        return LIVE_OBJ[0]
    cr.get_note = live_note

    def run(rest, answers, pick=None):
        LOG.clear(); api.writes.clear(); ANS[:] = list(answers); PICK[0] = pick
        xact.crmamount(rest)
        return list(LOG)

    def says(log):
        return [x[1] for x in log if x[0] == "say"]

    log = run("lb1:2026-11-14:S1", ["500"])
    a = [x for x in log if x[0] == "ask"]
    check("the question names the entry, shows the figure and is PREFILLED with it", a == [("ask", "S1 · 2026-11-14 - charged? (now 450 · Esc keeps)", "450")], a)
    check("the write: the live read as current, the one line changed, Paid recomputed", len(api.writes) == 1 and api.writes[0][:3] == ("lb1", REC, True) and "### 2026-11-14 · S1 · 2h · 500\nLines." in api.writes[0][3] and "Paid: 1250€" in api.writes[0][3], api.writes)
    check("the cache patched and the customer bullet re-synced with the new content", ("cache", "lb1", api.writes[0][3]) in log and ("bullet", "lb1", api.writes[0][3]) in log, log)
    check("the toast: old → new · Paid", says(log) == ["💶 S1 · 450 → 500 · Paid 1250€ · 2 sessions"], says(log))
    log = run("lb1:2026-11-21:S2", ["650"])
    check("a bare figure over 600€ lands as 650€, the 🫵 segment kept", api.writes and "### 2026-11-21 · S2 · 3h · 650€ · 🫵 60%" in api.writes[0][3] and says(log) == ["💶 S2 · 600€ → 650€ · Paid 1250€ · 2 sessions"], (api.writes, says(log)))
    log = run("lb1:2026-11-14:S1", [None])
    check("Esc keeps the amount, nothing written", not api.writes and says(log) == ["💶 S1 kept at 450"], (api.writes, says(log)))
    log = run("lb1:2026-11-14:S1", [""])
    check("a blank answer keeps it", not api.writes and says(log) == ["💶 S1 kept at 450"], says(log))
    log = run("lb1:2026-11-14:S1", ["450"])
    check("the same figure keeps it (no empty write)", not api.writes and says(log) == ["💶 S1 kept at 450"], says(log))
    log = run("lb1:2026-11-14:S1", ["abc"])
    check("not an amount: refused, kept", not api.writes and says(log) == ["💶 'abc' is not an amount · S1 kept at 450"], says(log))
    log = run("lb1:2026-11-14:S1", ["gift"])
    check("gift makes the session gratis and Paid drops it", api.writes and "### 2026-11-14 · S1 · 2h · gift" in api.writes[0][3] and "Paid: 750€" in api.writes[0][3] and says(log) == ["💶 S1 · 450 → gift · Paid 750€ · 2 sessions"], (api.writes, says(log)))
    log = run("lb1:2026-11-21:payment", ["120"], pick=H4)
    ch = [x for x in log if x[0] == "choose"]
    check("two payments on one day: the picker lists both full lines, the picked one changes", ch == [("choose", "Which payment on 2026-11-21?", [H3, H4])] and api.writes and "### 2026-11-21 · payment · - · 120€\nRest." in api.writes[0][3] and H3 in api.writes[0][3], (ch, api.writes))
    log = run("lb1:2026-11-21:payment", [], pick=None)
    check("Esc on that picker keeps everything", not api.writes and says(log) == ["Cancelled · amount kept"], says(log))
    log = run("lb1:2026-11-15:S1", [])
    check("an entry the note does not hold: an honest toast, no question", not api.writes and not [x for x in log if x[0] == "ask"] and says(log) == ["💶 S1 on 2026-11-15 is not in the logbook · run tsy"], says(log))
    # the hub road: a bare logbook, the verb picks the entry (Vex's screenshot
    # of the hub: "Why is that option not here as a third row like photos and
    # folders are?")
    log = run("lb1", ["700"], pick=H2)
    ch = [x for x in log if x[0] == "choose"]
    check("a bare logbook with several entries: the picker lists every header line", ch == [("choose", "Which entry?", [H1, H2, H3, H4])], ch)
    check("…the picked one changes, the figure keeps its symbol, the toast names it", api.writes and "### 2026-11-21 · S2 · 3h · 700€ · 🫵 60%" in api.writes[0][3] and says(log) == ["💶 S2 · 600€ → 700€ · Paid 1300€ · 2 sessions"], (api.writes, says(log)))
    log = run("lb1", [], pick=None)
    check("Esc on that picker keeps everything", not api.writes and says(log) == ["Cancelled · amount kept"], says(log))
    log = run("lb1:2026-11-14", [], pick=None)
    check("a date without a marker is the bare road (the picker), never a crash", ch and not api.writes and says(log) == ["Cancelled · amount kept"], says(log))
    ONE = LB.replace(f"{H2}\nShading.\n\n{H3}\nDeposit.\n\n{H4}\nRest.\n\n", "")
    LIVE["content"] = ONE
    log = run("lb1", ["90"])
    a = [x for x in log if x[0] == "ask"]
    check("a bare logbook with ONE entry: no picker, straight to the prefilled question", not [x for x in log if x[0] == "choose"] and a == [("ask", "S1 · 2026-11-14 - charged? (now 450 · Esc keeps)", "450")] and api.writes and "### 2026-11-14 · S1 · 2h · 90\n" in api.writes[0][3], (a, api.writes))
    LIVE["content"] = LB.split("## Sessions")[0] + "## Sessions\n\n## Notes\n"
    log = run("lb1", [])
    check("a logbook without entries: an honest toast", not api.writes and says(log) == ["💶 No entries in this logbook yet"], says(log))
    LIVE["content"] = LB
    log = run("", [])
    check("no logbook at all: says so", not api.writes and says(log) == ["💶 No logbook named"], says(log))
    SRC = open(os.path.join(ROOT, "Scripts", "xact.py"), encoding="utf-8").read()
    MAIN = SRC[SRC.index("\ndef main():"):]
    check("main() dispatches xact:crmamount with its rest", re.search(r'elif verb == "crmamount":\n\s+crmamount\(rest\)', MAIN) is not None)

    # ── 5. the money screens' session rows name their entry ───────────────
    browse._records_gate = lambda: None
    LBN = {"id": "lb1", "projectId": REC, "_projectId": REC, "title": "🎨 Ana • Fox", "content": LB, "tags": [areas.LOGBOOK_TAG], "kind": "NOTE"}
    DET = [
        {"date": "2026-11-14", "marker": "S1", "is_s": True, "amount": 450.0, "sym": "", "pre": False, "minutes": 120, "gratis": False, "cut": 50.0, "share": 225.0, "lb": LBN, "cust_tid": "c1", "cust_title": "Ana"},
        {"date": "2026-11-21", "marker": "S2", "is_s": True, "amount": 600.0, "sym": "€", "pre": False, "minutes": 180, "gratis": False, "cut": 60.0, "share": 360.0, "lb": LBN, "cust_tid": "c1", "cust_title": "Ana"},
    ]
    cr.entries_detailed = lambda: list(DET)
    cr.all_entries = lambda: [("2026-11-14", True, 450.0, "", False, 120, 225.0), ("2026-11-21", True, 600.0, "€", False, 180, 360.0)]
    cr.records_notes = lambda tag=None: [LBN]
    rows = browse.render_crmmoney("wk:2026-11-09", "")
    wke = [r for r in rows if str(r.get("uid", "")).startswith("wke-")]
    check("wk: the session row carries the logbook's variables AND its entry", len(wke) == 1 and wke[0]["variables"].get("task_id") == "lb1" and wke[0]["variables"].get("item_type") == "note" and wke[0]["variables"].get("entry_date") == "2026-11-14" and wke[0]["variables"].get("entry_marker") == "S1", wke and wke[0].get("variables"))
    check("wk: ⌘ stays the live Actions chord, back still stamped", wke and wke[0]["mods"]["cmd"]["valid"] and wke[0]["variables"].get("browse_back") == "ctx:crmmoney" and "⌘⚡" in wke[0]["subtitle"], wke and (wke[0]["mods"]["cmd"], wke[0]["subtitle"]))
    rows = browse.render_crmmoney("lb:lb1", "")
    lbe = [r for r in rows if str(r.get("uid", "")).startswith("lbe-")]
    check("lb: both ledger lines carry their entry, ⏎ still dead, ⌘ valid and announced", len(lbe) == 2 and all(not r["valid"] and r["mods"]["cmd"]["valid"] and "Adjust amount" in r["mods"]["cmd"]["subtitle"] for r in lbe) and [r["variables"]["entry_marker"] for r in lbe] == ["S1", "S2"] and all(r["variables"]["task_id"] == "lb1" for r in lbe), lbe)

    # ── 5b. the logbook hub's third row ───────────────────────────────────
    hub = browse.render_crmbook("lb1", "")
    uids = [r.get("uid") for r in hub]
    amt = next((r for r in hub if r.get("uid") == "bk-amount"), None)
    check("the hub lists 💶 Adjust amount right under 📸 Photos and 🦅 Folders", uids[-3:] == ["bk-sessphotos", "bk-folders", "bk-amount"], uids)
    check("…firing the bare verb, the logbook as its variables, the entries counted", amt is not None and amt["arg"] == "xact:crmamount:lb1" and amt["valid"] and amt["subtitle"] == "4 entries · pick one" and amt["variables"]["task_id"] == "lb1" and amt["mods"]["cmd"]["valid"], amt)
    ONE_N = dict(LBN, content=LB.replace(f"{H2}\nShading.\n\n{H3}\nDeposit.\n\n{H4}\nRest.\n\n", ""))
    cr.records_notes = lambda tag=None: [ONE_N]
    hub = browse.render_crmbook("lb1", "")
    amt = next((r for r in hub if r.get("uid") == "bk-amount"), None)
    check("one entry: the row shows it", amt is not None and amt["subtitle"] == "S1 · 450", amt)
    NONE_N = dict(LBN, content=LB.split("## Sessions")[0] + "## Sessions\n\n## Notes\n")
    cr.records_notes = lambda tag=None: [NONE_N]
    hub = browse.render_crmbook("lb1", "")
    check("no entries: no row", not any(r.get("uid") == "bk-amount" for r in hub), [r.get("uid") for r in hub])
    cr.records_notes = lambda tag=None: [LBN]

    # ── 6. the ⌘ menu: the row first, only when the row names an entry ────
    import actions                      # noqa: E402
    cache_store.set("projects", [{"id": REC, "name": "🗂️CRM • Records"}])
    cache_store.set("all_notes", [LBN])
    cache_store.set("all_tasks", [])
    cache_store.set(f"project_data_{REC}", {"project": {"id": REC}, "tasks": [LBN], "columns": []})

    def menu(env):
        saved = dict(os.environ)
        os.environ.update(env)
        argv = sys.argv
        sys.argv = ["actions.py", ""]
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                actions.main()
        finally:
            sys.argv = argv
            os.environ.clear()
            os.environ.update(saved)
        return json.loads(buf.getvalue())["items"]

    base = {"item_type": "note", "task_id": "lb1", "task_list_id": REC, "task_title": "🎨 Ana • Fox"}
    items = menu({**base, "entry_date": "2026-11-21", "entry_marker": "S2"})
    titles = [r["title"] for r in items]
    adj = next((r for r in items if r["title"] == "💶 Adjust amount"), None)
    check("a session row's ⌘ menu offers 💶 Adjust amount first after ↗️ Open, with the figure", adj is not None and titles[:2] == ["↗️ Open", "💶 Adjust amount"] and adj["subtitle"] == "S2 · 2026-11-21 · now 600€" and adj["arg"] == "xact:crmamount:lb1:2026-11-21:S2", (titles[:3], adj))
    check("…beside the logbook rows he knows (Photos, Folders)", "📸 Photos" in titles and "🦅 Folders" in titles, titles)
    items = menu(base)
    adj = next((r for r in items if r["title"] == "💶 Adjust amount"), None)
    check("a logbook row that names no entry still offers the row, bare verb, the entries counted", adj is not None and adj["arg"] == "xact:crmamount:lb1" and adj["subtitle"] == "4 entries · pick one", adj)
    cache_store.set("all_notes", [ONE_N])
    items = menu(base)
    adj = next((r for r in items if r["title"] == "💶 Adjust amount"), None)
    check("one entry on the logbook: the row shows it", adj is not None and adj["subtitle"] == "S1 · now 450" and adj["arg"] == "xact:crmamount:lb1", adj)
    cache_store.set("all_notes", [NONE_N])
    items = menu(base)
    check("no entries: no row", not any(r["title"] == "💶 Adjust amount" for r in items), [r["title"] for r in items][:6])
    cache_store.set("all_notes", [LBN])
    items = menu({**base, "entry_date": "2026-11-21", "entry_marker": "payment"})
    adj = next((r for r in items if r["title"] == "💶 Adjust amount"), None)
    check("two payments on a day: the row shows the first figure, the verb asks which", adj is not None and adj["subtitle"] == "payment · 2026-11-21 · now 100€", adj)

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        sys.exit(1)
