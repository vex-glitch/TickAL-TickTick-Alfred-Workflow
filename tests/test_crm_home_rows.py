#!/usr/bin/env python3
"""The unified home lists 🗂 CRM and 🎬 Content directly (Vex 2026-12-03:
"move rows CRM and Content which are currently buried in Manage to this
main row so it is easier to access them with less clicks"): the two Manage
groups are home rows, 🎛 Manage is gone, a group's ⌃ lands on the home.
Pure: crm_home's table and browse's renderers, no network.

    python3 tests/test_crm_home_rows.py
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
    TMP = tempfile.mkdtemp(prefix="tickal-home-")
    os.environ["HOME"] = TMP                       # run files, never Vex's
    os.environ["crm_records_list_id"] = "6a4e50e9842a1194a7c681e1"
    os.environ["crm_list_id"] = "69fed9d51fe6d10d8510bf15"
    import cache as cache_store                    # noqa: E402
    cache_store.CACHE_DIR = os.path.join(TMP, "cache")
    os.makedirs(cache_store.CACHE_DIR)
    import crm_home                     # noqa: E402
    import browse                       # noqa: E402

    FAILS, COUNT = [], [0]

    def check(name, cond, detail=""):
        COUNT[0] += 1
        if cond:
            print(f"  ok   {name}")
        else:
            FAILS.append(name)
            print(f"  FAIL {name}" + (f"\n       {detail}" if detail != "" else ""))

    order = crm_home.HOME_ORDER
    check("the home: Calendar · Logbooks · Customers · Pipelines · CRM · Content · Money · Stats, no Manage", order == ("cal", "logs", "cust", "pipes", "crm", "content", "money", "stats") and "manage" not in crm_home.ROWS, order)
    check("🗂 CRM and 🎬 Content open the two Manage groups directly", crm_home.ROWS["crm"][0] == "🗂 CRM" and crm_home.ROWS["crm"][2:] == ("ctx", "ctx:manage:crm") and crm_home.ROWS["content"][0] == "🎬 Content" and crm_home.ROWS["content"][2:] == ("ctx", "ctx:manage:content"), (crm_home.ROWS["crm"], crm_home.ROWS["content"]))
    check("both uid tables name every row", set(crm_home.MENU_UIDS) == set(order) == set(crm_home.HUB_UIDS))
    rows = list(crm_home.rows_for(crm_home.HUB_ORDER, crm_home.HUB_UIDS, "hub-", live=False))
    check("rows_for yields the eight rows in order", [r[1] for r in rows] == ["📅 Calendar", "🎨 Logbooks", "👥 Customers", "🎬 Pipelines", "🗂 CRM", "🎬 Content", "💰 Money", "📊 Stats"], [r[1] for r in rows])

    browse._records_gate = lambda: None
    hub = browse.render_crmhub("")
    titles = [r["title"] for r in hub]
    check("the in-browse home renders them, CRM and Content where Manage sat", titles[4:6] == ["🗂 CRM", "🎬 Content"] and "🎛 Manage" not in titles, titles)
    crm = browse.render_manage(["crm"], "")
    check("the CRM group lists its verbs and ⌃ goes to the home, not to Manage", [r["title"] for r in crm][:2] == ["➕ New customer", "➕ New tattoo"] and all(r["variables"].get("browse_back") == "ctx:crmhub" for r in crm), ([r["title"] for r in crm], crm[0].get("variables")))
    content = browse.render_manage(["content"], "")
    check("the Content group too", any(r["title"] == "📸 Images → tattoo" for r in content) and all(r["variables"].get("browse_back") == "ctx:crmhub" for r in content), [r["title"] for r in content])
    bare = browse.render_manage([], "")
    check("the bare ctx:manage still renders the pair for an old caller", [r["title"] for r in bare] == ["🗂 CRM", "🎬 Content"], [r["title"] for r in bare])

    print(f"\n{COUNT[0] - len(FAILS)}/{COUNT[0]} ok")
    if FAILS:
        print("FAILED:", ", ".join(FAILS))
        sys.exit(1)
