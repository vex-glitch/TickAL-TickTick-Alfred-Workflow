#!/usr/bin/env python3
"""[[300]] - the charged amount in the session TASK's name (Vex 2026-12-03:
"Once the session is completed (or backfilled), in the name of the task,
there should be amount charged added as a number to the end. Separated by a
space and inside double brackets like this [[300]]"). The title grammar
tolerates the tail (marker, forecast, is_session_task), cr.title_with_amount
dresses a title (an old tail and the forecast tail give way), and
xact._stamp_task_amount writes it: at ✅ Session done and a no-show's kept
deposit BEFORE the completion, at a past session's open-task tick, on the
backlog import's finished task and when 💶 Adjust amount changes the figure.
Pure: fake api, no network.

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
    os.environ.pop("crm_cut", None)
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

    # ── 2. amount_text: the bare number ───────────────────────────────────
    A = cr.amount_text
    check("amount_text: the number, whatever dressed it", A("300") == "300" and A("300€") == "300" and A("$300") == "300" and A(" 300 ") == "300")
    check("amount_text: thousands and decimals", A("1,840") == "1840" and A("1.840") == "1840" and A("62,5") == "62.5" and A("250.50") == "250.5" and A("1,250.50") == "1250.5")
    check("amount_text: a refund keeps its sign", A("-100") == "-100" and A("−100") == "-100")
    check("amount_text: no number = None", A("gift") is None and A("") is None and A(None) is None and A("free") is None)

    # ── 3. title_with_amount ──────────────────────────────────────────────
    W = cr.title_with_amount
    check("a plain session title gains the tail", W(T, "300") == T + " [[300]]" and W(T, "300€") == T + " [[300]]")
    check("the booking's forecast tail gives way to the charged figure", W(T + " - 400", "300") == T + " [[300]]" and W(T + " - 400 €", "300") == T + " [[300]]")
    check("an older amount tail is replaced, never doubled", W(T + " [[200]]", "300") == T + " [[300]]" and W(T + " - 400 [[200]]", "300") == T + " [[300]]")
    check("no number (a gift): the tail comes off, the forecast stays", W(T + " [[200]]", "gift") == T and W(T + " - 400", "gift") == T + " - 400" and W(T, "") == T)
    check("a Consult and the legacy prefix form take the tail too", W(TC, "50") == TC + " [[50]]" and W("S2 🎨 Ana • Fox", "300") == "S2 🎨 Ana • Fox [[300]]")
    check("a title without a session marker is untouched (never a Prepare task)", W("Prepare for Ana • Fox", "300") == "Prepare for Ana • Fox" and W("", "300") == "")

    # ── 4. the stamp helper ───────────────────────────────────────────────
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
    chip = xact._stamp_task_amount(CRM, "t1", T + " - 400", "300€")
    check("the stamp writes the dressed title on the live task and patches the cache", chip == " · [[300]]" and api.writes == [("t1", CRM, {"title": T + " [[300]]"})] and ("cache", "t1", {"title": T + " [[300]]"}) in LOG, (chip, api.writes, LOG))
    api.writes.clear(); LOG.clear()
    chip = xact._stamp_task_amount(CRM, "t1", T + " [[300]]", "300")
    check("nothing changes: no write, no chip", chip == "" and not api.writes, (chip, api.writes))
    chip = xact._stamp_task_amount(CRM, "t1", T, "gift")
    check("a gift on an untailed title: no write, no chip", chip == "" and not api.writes, (chip, api.writes))
    chip = xact._stamp_task_amount(CRM, "t1", T + " [[300]]", "gift")
    check("a gift takes an old tail off and says so", chip == " · amount tail off" and api.writes == [("t1", CRM, {"title": T})], (chip, api.writes))
    xact._api = lambda: _API(fail=True)
    chip = xact._stamp_task_amount(CRM, "t1", T, "300")
    check("a failed write is a chip, never a raise", chip == " · title not stamped: RuntimeError", chip)
    xact._api = lambda: api

    # ── 5. the roads that stamp (a static read of xact.py) ────────────────
    SRC = open(os.path.join(ROOT, "Scripts", "xact.py"), encoding="utf-8").read()
    done = SRC[SRC.index("\ndef sessiondone("):SRC.index("\ndef ", SRC.index("\ndef sessiondone(") + 10)]
    i_stamp = done.index("stamp = _stamp_task_amount(pid, tid, title, charged) if is_s else \"\"")
    i_done = done.index("_api().complete_task(pid, tid)", i_stamp)
    check("✅ Session done stamps the title BEFORE completing the task, sessions only", i_stamp < i_done and "tail = photo + dated + _commute_tick(tid, t) + stamp" in done)
    i_ns = done.index("if (kept or \"\").strip() else \"\")")
    check("a no-show's kept deposit stamps before its completion too", done.index("_stamp_task_amount(pid, tid, title, kept)") < done.index("_api().complete_task(pid, tid)") and "commute_bit += stamp" in done and i_ns > 0)
    past = SRC[SRC.index("\ndef crmpast("):SRC.index("\n_IMG_EXTS")]
    check("a past session's open-task tick stamps with the price", "st = _stamp_task_amount(tp, t[\"id\"], ti, charged)" in past and past.index("st = _stamp_task_amount") < past.index("_api().complete_task(tp, t[\"id\"])"))
    imp = SRC[SRC.index("\ndef _import_calendar_task("):SRC.index("\ndef crmimport(")]
    check("the backlog import's task is dressed with the total", "cr.title_with_amount(" in imp and "charged=total" in SRC[SRC.index("\ndef crmimport("):SRC.index("\ndef _backfill_taken(")])

    # ── 6. 💶 Adjust amount re-stamps the linked calendar task ────────────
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
    check("after the entry rewrite the linked task's name follows: [[500]], the forecast gone", titles == [("t1", CRM, {"title": T1.replace(" - 400", "") + " [[500]]"})], (titles, SAID))
    check("…and the toast says so", SAID[-1] == "💶 S1 · 450 → 500 · Paid 500€ · 1 session · [[500]]", SAID)
    cr.calendar_tasks_of = lambda tid, open_only=False: []
    api.writes.clear(); ANS[:] = ["520"]
    xact.crmamount("lb1:2026-11-14:S1")
    check("no linked task (older than the pool): the entry changes, the toast carries no task chip", SAID[-1] == "💶 S1 · 450 → 520 · Paid 520€ · 1 session" and not [w for w in api.writes if "title" in w[2]], (SAID, api.writes))

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        sys.exit(1)
