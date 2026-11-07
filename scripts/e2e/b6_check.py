"""B6 messaging: priority notices, the platform-admin phone switch, teacher -> parent, student inquiry.
Seed first: python scripts/e2e/b6_seed.py (see README). Reads /tmp/e2e6.db to count phone sends."""
import os, sqlite3, time, httpx
from playwright.sync_api import sync_playwright
API = "http://localhost:8000"; BASE = "http://localhost:4173"; os.makedirs("/tmp/shots", exist_ok=True)
def tok(path, body): r = httpx.post(API + path, json=body); r.raise_for_status(); return r.json()["access_token"]
IA = tok("/auth/institute-login", {"phone": "9500000001", "password": "pw1234"})
TE = tok("/auth/login", {"phone": "9100000005", "password": "pw1234"})
ST = tok("/auth/student-login", {"phone": "9200000051", "password": "1234"})
PA = tok("/auth/parent-login", {"student_phone": "9200000051", "pin": "4321"})
AD = tok("/admin/login", {"phone": "9000000001", "password": "pw1234"})
H = lambda t: {"Authorization": "Bearer " + t}
bad = []
def sends(like): return sqlite3.connect("/tmp/e2e6.db").execute("select count(*) from notification_logs where message like ?", (like,)).fetchone()[0]
def ctx(br, token, role, w=1280, dark=False):
    c = br.new_context(viewport={"width": w, "height": 1000})
    c.add_init_script(f"localStorage.setItem('wandor_token','{token}');localStorage.setItem('wandor_role','{role}');" + ("localStorage.setItem('wandor_theme','dark');" if dark else ""))
    pg = c.new_page()
    pg.on("response", lambda r: bad.append((r.status, r.request.method, r.url.replace(API, ""))) if r.status >= 400 else None)
    pg.on("console", lambda m: print("CONSOLE", m.type, m.text) if m.type == "error" else None)
    return pg
with sync_playwright() as p:
    br = p.chromium.launch()
    # 1. institute admin posts an IMPORTANT notice while the switch is OFF
    pg = ctx(br, IA, "institute_admin"); pg.goto(BASE + "/institute/oversight"); pg.wait_for_selector("#ia-priority")
    pg.fill("#ia-title", "Centre closed Friday"); pg.fill("#ia-body", "Holiday for the festival"); pg.select_option("#ia-priority", "important")
    print("hint (switch OFF):", pg.locator(".prio-hint").inner_text())
    pg.get_by_role("button", name="Post announcement").click(); pg.wait_for_selector("#announce .badge-flag")
    print("list badge:", pg.locator("#announce .badge-flag").first.inner_text(), "| phone sends:", sends("Important notice%"))
    # 2. platform admin turns the switch ON
    pg = ctx(br, AD, "platform_admin"); pg.on("dialog", lambda d: d.accept()); pg.goto(BASE + "/admin")
    pg.get_by_role("button", name="Turn phone messages on for Bright Minds").wait_for()
    pg.screenshot(path="/tmp/shots/b6_admin_before.png", full_page=True)
    pg.get_by_role("button", name="Turn phone messages on for Bright Minds").click()
    pg.get_by_role("button", name="Turn phone messages off for Bright Minds").wait_for(); print("admin toggle now On")
    pg.screenshot(path="/tmp/shots/b6_admin_after.png", full_page=True)
    # 3. same admin, switch ON: hint changes, notice reaches phones (4 phones: 2 students + 2 parents)
    pg = ctx(br, IA, "institute_admin"); pg.goto(BASE + "/institute/oversight"); pg.wait_for_selector("#ia-priority")
    pg.fill("#ia-title", "PTM Saturday"); pg.fill("#ia-body", "Parent meeting at 5"); pg.select_option("#ia-priority", "important")
    print("hint (switch ON):", pg.locator(".prio-hint").inner_text())
    pg.screenshot(path="/tmp/shots/b6_institute_form.png", full_page=True)
    pg.get_by_role("button", name="Post announcement").click(); pg.wait_for_selector("#announce .td-ann >> text=PTM Saturday")
    for _ in range(40):
        if sends("Important notice: PTM%") >= 4: break
        time.sleep(1)
    print("phone sends for the important notice:", sends("Important notice: PTM%"), "| for the first one (switch was off):", sends("Important notice: Centre%"))
    pg.fill("#ia-title", "Test Monday"); pg.fill("#ia-body", "Chapter 3"); pg.get_by_role("button", name="Post announcement").click(); time.sleep(2)
    print("normal notice phone sends (expect 0):", sends("Important notice: Test%"))
    # 4. teacher messages a parent without a login, then one with a login
    pg = ctx(br, TE, "teacher"); pg.goto(BASE + "/"); pg.wait_for_selector("#pm-student")
    pg.select_option("#pm-student", label="Farah Khan (Batch Alpha)"); pg.fill("#pm-body", "Farah missed class today")
    print("teacher hint (no parent login, switch ON):", pg.locator("#messages small[role=note]").inner_text())
    pg.get_by_role("button", name="Send message").click(); pg.wait_for_selector("#messages .td-note-ok")
    pg.select_option("#pm-student", label="Chitra Sen (Batch Alpha)"); pg.fill("#pm-body", "Chitra scored well")
    print("teacher hint (parent has login):", pg.locator("#messages small[role=note]").inner_text())
    pg.get_by_role("button", name="Send message").click(); pg.wait_for_selector("#messages .td-ann >> text=Chitra scored well")
    print("sent list:", pg.locator("#messages .td-inbox-main .td-ann strong").all_inner_texts())
    time.sleep(1); print("phone sends to the no-login parent:", sends("Meera Iyer about Farah%"), "| to the parent with a login (expect 0):", sends("Meera Iyer about Chitra%"))
    pg.screenshot(path="/tmp/shots/b6_teacher_messages.png", full_page=True)
    # 5. student inquiry -> teacher sees it; student UI at 390 dark
    pg = ctx(br, ST, "student", w=390, dark=True); pg.goto(BASE + "/home"); pg.wait_for_selector("#inq-body")
    pg.fill("#inq-body", "Please call me about the physics test"); pg.get_by_role("button", name="Send", exact=True).click()
    pg.wait_for_selector("text=Sent. Your teacher will see it")
    print("student overflow x:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
    pg.locator("#contact").scroll_into_view_if_needed(); pg.screenshot(path="/tmp/shots/b6_student_390_dark.png", full_page=True)
    pg = ctx(br, TE, "teacher"); pg.goto(BASE + "/"); pg.wait_for_selector("#messages")
    pg.wait_for_selector("#messages >> text=Please call me about the physics test")
    print("teacher sees the inquiry; teacher bell kinds:", [x["kind"] for x in httpx.get(API + "/notifications", headers=H(TE)).json()["items"]])
    # 6. parent sees the teacher's message + the Important badge (390 dark)
    pg = ctx(br, PA, "parent", w=390, dark=True); pg.goto(BASE + "/parent"); pg.wait_for_selector("text=Messages from teachers")
    print("parent message:", pg.locator(".pr-reqs").first.inner_text().replace("\n", " | ")[:120])
    print("parent sees Important badge:", pg.locator("#announcements .badge-flag").count() >= 1, "| overflow x:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
    pg.screenshot(path="/tmp/shots/b6_parent_390_dark.png", full_page=True)
    print("parent bell kinds:", sorted({x["kind"] for x in httpx.get(API + "/notifications", headers=H(PA)).json()["items"]}))
    br.close()
print("HTTP >= 400:", bad)
