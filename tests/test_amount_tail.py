#!/usr/bin/env python3
"""[[80]] - HIS CUT in the session TASK's name (Vex 2026-12-03: "Once the
session is completed (or backfilled), in the name of the task, there should
be amount charged added as a number to the end. Separated by a space and
inside double brackets like this [[300]]", then the same day: "When I said
charged in the name [[160]], I meant my cut. So [[80]]"). The title grammar
tolerates the tail (marker, forecast, is_session_task), cr.cut_text turns
the charged answer into his share at the percentage in force, cr.header_cut
reads that percentage for one entry line, cr.title_with_amount dresses a
title (an old tail and the forecast tail give way), and
xact._stamp_task_amount(pid, tid, title, charged, percent) writes it: at ✅
Session done and a no-show's kept deposit BEFORE the completion, at a past
session's open-task tick, on the backlog import's finished task and when 💶
Adjust amount changes the figure. Pure: fake api, no network.

    python3 tests/test_amount_tail.py
"""
if __name__ != "__main__":      # imported by unittest: tests/harness.py
    import harness
    load_tests = harness.script_suite(__file__)
else:
    import os
    import re
    import sys
    import tempfile

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.path.insert(0, os.path.join(ROOT, "Scripts"))
    TMP = tempfile.mkdtemp(prefix="tickal-tail-")
    os.environ["HOME"] = TMP                       # run files, never Vex's
    os.environ["crm_records_list_id"] = "6a4e50e9842a1194a7c681e1"
    os.environ["crm_list_id"] = "69fed9d51fe6d10d8510bf15"
    os.environ["crm_records_tags"] = "🗂️Customer, 🗂️Logbook, 🗂️Lead, 🗂️Archive"
    os.environ.pop("crm_cut", None)                # the global default: 50
    import cache as cache_store                    # noqa: E402
    cache_store.CACHE_DIR = os.path.join(TMP, "cache")
    os.makedirs(cache_store.CACHE_DIR)
    import areas                        # noqa: E402
    import crm_records as cr            # noqa: E402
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

    T = f"[🎨 Ana • Fox](https://ticktick.com/webapp/#p/{REC}/tasks/lb1) S2"
    TC = f"[🎨 Ana • Fox](https://ticktick.com/webapp/#p/{REC}/tasks/lb1) Consult"

    # ── 1. the grammar tolerates the tail ─────────────────────────────────
    check("marker and S-number read through the tail", cr.title_marker(T + " [[300]]") == "S2" and cr.title_snum(T + " [[300]]") == 2 and cr.title_marker(TC + " [[50]]") == "Consult")
    check("is_session_task holds with the tail (the gates keep working)", cr.is_session_task(T + " [[300]]") and cr.is_session_task(T + " - 400 [[300]]"))
    check("a forecast before the tail still reads, and the tail alone is no forecast", cr.title_forecast(T + " - 400 [[300]]") == "400" and cr.title_forecast(T + " [[300]]") == "" and cr.title_marker(T + " - 400 [[300]]") == "S2")
    check("title_amount reads the tail", cr.title_amount(T + " [[300]]") == "300" and cr.title_amount(T + " [[1840]]") == "1840" and cr.title_amount(T) == "" and cr.title_amount(T + " - 400") == "")
    check("a tail that is not at the end is nothing", cr.title_amount("[[300]] " + T) == "" and cr.title_marker("[[300]] " + T) == "S2")

    # ── 2. amount_text and cut_text: the bare number, then his share ──────
    A = cr.amount_text
    check("amount_text: the number, whatever dressed it", A("300") == "300" and A("300€") == "300" and A("$300") == "300" and A(" 300 ") == "300")
    check("amount_text: thousands and decimals", A("1,840") == "1840" and A("1.840") == "1840" and A("62,5") == "62.5" and A("250.50") == "250.5" and A("1,250.50") == "1250.5")
    check("amount_text: a refund keeps its sign", A("-100") == "-100" and A("−100") == "-100")
    check("amount_text: no number = None", A("gift") is None and A("") is None and A(None) is None and A("free") is None)
    C = cr.cut_text
    check("cut_text: his cut at the percentage - 160 at 50 is 80 (Vex: 'I meant my cut. So [[80]]')", C("160", 50) == "80" and C("160€", 50.0) == "80" and C("260", 50) == "130" and C("450€", 60) == "270")
    check("cut_text: decimals stay honest, thousands read", C("62,5", 50) == "31.25" and C("165", 50) == "82.5" and C("1,840", 50) == "920" and C("100", 33.3) == "33.3" and C("300", 100) == "300")
    check("cut_text: the cut off (None) = the whole figure is his", C("300", None) == "300" and C("300€", None) == "300")
    check("cut_text: a refund halves with its sign, a gift is None", C("-100", 50) == "-50" and C("gift", 50) is None and C("", 50) is None and C(None, 60) is None)

    # ── 3. title_with_amount (the figure handed in is what the tail wears) ─
    W = cr.title_with_amount
    check("a plain session title gains the tail", W(T, "300") == T + " [[300]]" and W(T, "300€") == T + " [[300]]")
    check("the booking's forecast tail gives way to the figure", W(T + " - 400", "300") == T + " [[300]]" and W(T + " - 400 €", "300") == T + " [[300]]")
    check("an older amount tail is replaced, never doubled", W(T + " [[200]]", "300") == T + " [[300]]" and W(T + " - 400 [[200]]", "300") == T + " [[300]]")
    check("no number (a gift): the tail comes off, the forecast stays", W(T + " [[200]]", "gift") == T and W(T + " - 400", "gift") == T + " - 400" and W(T, "") == T and W(T + " [[200]]", None) == T)
    check("a Consult and the legacy prefix form take the tail too", W(TC, "50") == TC + " [[50]]" and W("S2 🎨 Ana • Fox", "300") == "S2 🎨 Ana • Fox [[300]]")
    check("a title without a session marker is untouched (never a Prepare task)", W("Prepare for Ana • Fox", "300") == "Prepare for Ana • Fox" and W("", "300") == "")

    # ── 4. header_cut: the percentage in force for ONE entry line ─────────
    HA = "### 2026-11-14 · S1 · 2h · 450"
    HB = "### 2026-11-21 · S2 · 3h · 600€ · 🫵 60%"
    HC = "### 2026-11-28 · S3 · 1h · 100"
    CONTENT = f"Paid: 1150€ · 3 sessions\n\n## Sessions\n\n{HA}\nLines.\n\n{HB}\n\n{HC}\n\n## Notes\n"
    check("header_cut: a bare first entry = the global cut, its own 🫵 = that, the next inherits it", cr.header_cut(CONTENT, HA) == 50 and cr.header_cut(CONTENT, HB) == 60 and cr.header_cut(CONTENT, HC) == 60, [cr.header_cut(CONTENT, h) for h in (HA, HB, HC)])
    check("header_cut: a line that is not there = the global cut", cr.header_cut(CONTENT, "### 2026-12-01 · S4 · 1h · 50") == 50 and cr.header_cut("", HA) == 50)
    os.environ["crm_cut"] = "100"
    check("header_cut with the cut off: None for a bare entry, the 🫵 segment still rules its own", cr.header_cut(CONTENT, HA) is None and cr.header_cut(CONTENT, HB) == 60 and cr.header_cut(CONTENT, HC) == 60)
    os.environ.pop("crm_cut", None)

    # ── 5. the stamp helper ───────────────────────────────────────────────
    LOG = []

    class _API:
        def __init__(self, fail=False):
            self.writes, self.fail = [], fail

        def update_task(self, tid, pid, current=None, **f):
            if self.fail:
                raise RuntimeError("down")
            self.writes.append((tid, pid, f))
            return {"id": tid, "projectId": pid, **f}

    api = _API()
    xact._api = lambda: api
    cr._patch_cache = lambda tid, **f: LOG.append(("cache", tid, f))
    chip = xact._stamp_task_amount(CRM, "t1", T + " - 400", "300€", 50)
    check("the stamp writes HIS CUT on the live task ([[150]] of 300 at 50) and patches the cache", chip == " · 🫵 [[150]]" and api.writes == [("t1", CRM, {"title": T + " [[150]]"})] and ("cache", "t1", {"title": T + " [[150]]"}) in LOG, (chip, api.writes, LOG))
    api.writes.clear(); LOG.clear()
    chip = xact._stamp_task_amount(CRM, "t1", T + " [[160]]", "160", 50)
    check("the December case: a title wearing the charged 160 is re-stamped [[80]]", chip == " · 🫵 [[80]]" and api.writes == [("t1", CRM, {"title": T + " [[80]]"})], (chip, api.writes))
    api.writes.clear(); LOG.clear()
    chip = xact._stamp_task_amount(CRM, "t1", T, "450", 60)
    check("another shop's 60%: [[270]] of 450", chip == " · 🫵 [[270]]" and api.writes == [("t1", CRM, {"title": T + " [[270]]"})], (chip, api.writes))
    api.writes.clear(); LOG.clear()
    chip = xact._stamp_task_amount(CRM, "t1", T, "300", None)
    check("the cut off: the whole figure is his, [[300]]", chip == " · 🫵 [[300]]" and api.writes == [("t1", CRM, {"title": T + " [[300]]"})], (chip, api.writes))
    api.writes.clear(); LOG.clear()
    chip = xact._stamp_task_amount(CRM, "t1", T + " [[150]]", "300", 50)
    check("nothing changes: no write, no chip", chip == "" and not api.writes, (chip, api.writes))
    chip = xact._stamp_task_amount(CRM, "t1", T, "gift", 50)
    check("a gift on an untailed title: no write, no chip", chip == "" and not api.writes, (chip, api.writes))
    chip = xact._stamp_task_amount(CRM, "t1", T + " [[150]]", "gift", 50)
    check("a gift takes an old tail off and says so", chip == " · amount tail off" and api.writes == [("t1", CRM, {"title": T})], (chip, api.writes))
    xact._api = lambda: _API(fail=True)
    chip = xact._stamp_task_amount(CRM, "t1", T, "300", 50)
    check("a failed write is a chip, never a raise", chip == " · title not stamped: RuntimeError", chip)
    xact._api = lambda: api

    # ── 6. the roads that stamp (a static read of xact.py) ────────────────
    SRC = open(os.path.join(ROOT, "Scripts", "xact.py"), encoding="utf-8").read()
    done = SRC[SRC.index("\ndef sessiondone("):SRC.index("\ndef ", SRC.index("\ndef sessiondone(") + 10)]
    i_stamp = done.index("stamp = _stamp_task_amount(pid, tid, title, charged, pct) if is_s else \"\"")
    i_done = done.index("_api().complete_task(pid, tid)", i_stamp)
    check("✅ Session done stamps the title BEFORE completing the task, sessions only, at the percentage the entry gets", i_stamp < i_done and "tail = photo + dated + _commute_tick(tid, t) + stamp" in done and done.rindex("pct = cut if cut is not None else d_cut") < i_stamp)
    i_ns = done.index("_stamp_task_amount(pid, tid, title, kept, pct)")
    check("a no-show's kept deposit stamps before its completion too, at the logbook's percentage in force", i_ns < done.index("_api().complete_task(pid, tid)") and "commute_bit += stamp" in done and done.index("pct = cr.last_cut((_record_by_id(log_tid) or {}).get(\"content\") or \"\")") < i_ns)
    past = SRC[SRC.index("\ndef crmpast("):SRC.index("\n_IMG_EXTS")]
    check("a past session's open-task tick stamps with the price at the entry's percentage", "st = _stamp_task_amount(tp, t[\"id\"], ti, charged, pct)" in past and past.index("pct = cut if cut is not None else d_cut") < past.index("st = _stamp_task_amount") < past.index("_api().complete_task(tp, t[\"id\"])"))
    imp = SRC[SRC.index("\ndef _import_calendar_task("):SRC.index("\ndef crmimport(")]
    check("the backlog import's task is dressed with his cut of the total at the import's percentage", "cr.cut_text(charged, percent))" in imp and "charged=total, percent=cut" in SRC[SRC.index("\ndef crmimport("):SRC.index("\ndef _backfill_taken(")])
    adj = SRC[SRC.index("\ndef crmamount("):SRC.index("\ndef crmedit(")]
    check("💶 Adjust amount reads the line's percentage (header_cut) before re-stamping the linked task", "pct = cr.header_cut(content, head)" in adj and adj.index("pct = cr.header_cut(content, head)") < adj.index("_stamp_task_amount(") and "t.get(\"title\") or \"\", new, pct)" in adj)

    # ── 7. 💶 Adjust amount re-stamps the linked calendar task with the cut ─
    H1 = "### 2026-11-14 · S1 · 2h · 450"
    LB = (f"👤 [👤 Ana](https://ticktick.com/webapp/#p/{REC}/tasks/c1) · Started 2026-11-14 · Finished -\n"
          f"Paid: 450€ · 1 session\n\n## Sessions\n\n{H1}\nLines.\n\n## Notes\n")
    LIVE = {"id": "lb1", "projectId": REC, "title": "🎨 Ana • Fox", "content": LB, "tags": [areas.LOGBOOK_TAG]}
    T1 = f"[🎨 Ana • Fox](https://ticktick.com/webapp/#p/{REC}/tasks/lb1) S1 - 400"
    SAID, ANS = [], []
    xact._records_ready = lambda: True
    xact._crm_say = SAID.append
    xact._ask = lambda prompt, **kw: ANS.pop(0)
    cr.get_note = lambda tid, hint=None: dict(LIVE)
    cr._fresher_content = lambda tid, live: live
    cr._api = lambda: api
    cr.sync_customer_bullet = lambda lb: None
    cr.calendar_tasks_of = lambda tid, open_only=False: [{"id": "t1", "_projectId": CRM, "title": T1, "status": 2}]
    api.writes.clear(); LOG.clear(); ANS[:] = ["500"]
    xact.crmamount("lb1:2026-11-14:S1")
    titles = [w for w in api.writes if "title" in w[2]]
    check("after the entry rewrite the linked task's name follows: [[250]] (500 at the global 50), the forecast gone", titles == [("t1", CRM, {"title": T1.replace(" - 400", "") + " [[250]]"})], (titles, SAID))
    check("…and the toast says so", SAID[-1] == "💶 S1 · 450 → 500 · Paid 500€ · 1 session · 🫵 [[250]]", SAID)
    LIVE["content"] = LB.replace(H1, H1 + " · 🫵 60%")
    api.writes.clear(); ANS[:] = ["500"]
    xact.crmamount("lb1:2026-11-14:S1")
    titles = [w for w in api.writes if "title" in w[2]]
    check("an entry with its own 🫵 60%: the task wears [[300]] of 500", titles == [("t1", CRM, {"title": T1.replace(" - 400", "") + " [[300]]"})] and SAID[-1].endswith(" · 🫵 [[300]]"), (titles, SAID))
    LIVE["content"] = LB
    cr.calendar_tasks_of = lambda tid, open_only=False: []
    api.writes.clear(); ANS[:] = ["520"]
    xact.crmamount("lb1:2026-11-14:S1")
    check("no linked task (older than the pool): the entry changes, the toast carries no task chip", SAID[-1] == "💶 S1 · 450 → 520 · Paid 520€ · 1 session" and not [w for w in api.writes if "title" in w[2]], (SAID, api.writes))

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        sys.exit(1)
