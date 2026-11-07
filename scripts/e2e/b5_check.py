"""B5: institute admin classes + tests page. Seed first: python scripts/e2e/b5_seed.py (see README)."""
import os, httpx
from playwright.sync_api import sync_playwright
API = "http://localhost:8000"; BASE = "http://localhost:4173"; os.makedirs("/tmp/shots", exist_ok=True)
def tok(path, body): r = httpx.post(API + path, json=body); r.raise_for_status(); return r.json()["access_token"]
A = tok("/auth/institute-login", {"phone": "9500000001", "password": "pw1234"})
TEACH = tok("/auth/login", {"phone": "9100000005", "password": "pw1234"})
STU = tok("/auth/student-login", {"phone": "9200000051", "password": "1234"})
H = lambda t: {"Authorization": "Bearer " + t}
bad = []
def unread(t): return httpx.get(API + "/notifications", headers=H(t)).json()
def kinds(t): return [x["kind"] for x in unread(t)["items"]]
with sync_playwright() as p:
    br = p.chromium.launch(); c = br.new_context(viewport={"width": 1280, "height": 1100})
    c.add_init_script(f"localStorage.setItem('wandor_token','{A}');localStorage.setItem('wandor_role','institute_admin');")
    pg = c.new_page(); pg.on("response", lambda r: bad.append((r.status, r.request.method, r.url.replace(API, ""))) if r.status >= 400 else None)
    pg.on("console", lambda m: print("CONSOLE", m.type, m.text) if m.type == "error" else None)
    pg.goto(BASE + "/institute/classes"); pg.wait_for_selector("#timetable tbody tr")
    rows = pg.locator("#timetable tbody > tr:not(.ic-sub)")
    print("timetable rows:", rows.count())
    for i in range(rows.count()): print("  ", " | ".join(rows.nth(i).inner_text().split("\n")[:6]))
    print("sidebar has Classes + Tests links:", pg.get_by_role("link", name="Classes").count() >= 1, pg.get_by_role("link", name="Tests").count() >= 1)

    # attendance roster of the finished Physics class
    phys = rows.filter(has_text="Physics"); phys.get_by_role("button", name="Attendance").click()
    pg.wait_for_selector(".ic-roster")
    print("roster:", [l.replace("\n", ": ") for l in pg.locator(".ic-roster li").all_inner_texts()])
    pg.screenshot(path="/tmp/shots/b5_timetable_attendance.png", full_page=True)
    phys.get_by_role("button", name="Hide").click()
    print("finished class has Move/Cancel buttons (should be 0/0):", phys.get_by_role("button", name="Move").count(), phys.get_by_role("button", name="Cancel").count())

    # move Mathematics
    m = rows.filter(has_text="Mathematics"); m.get_by_role("button", name="Move").click()
    pg.wait_for_selector(".ic-form")
    start = pg.locator("input[type=datetime-local]").first.input_value(); print("move form start:", start)
    pg.locator("input[type=datetime-local]").first.fill("2026-12-20T10:00"); pg.locator("input[type=datetime-local]").nth(1).fill("2026-12-20T11:00")
    pg.get_by_placeholder("Shown to students and parents").fill("Exam clash")
    pg.get_by_role("button", name="Move class").click(); pg.wait_for_selector(".ic-ok-note")
    print("notice:", pg.locator(".ic-ok-note").first.inner_text())
    print("student bell after move:", kinds(STU), "| teacher:", kinds(TEACH), "| admin:", kinds(A))

    # cancel Chemistry (batch Beta) with a reason
    ch = pg.locator("#timetable tbody > tr:not(.ic-sub)").filter(has_text="Chemistry"); ch.get_by_role("button", name="Cancel").click()
    pg.get_by_placeholder("Shown to students and parents").fill("Teacher unwell")
    pg.get_by_role("button", name="Yes, cancel the class").click(); pg.wait_for_selector(".ic-ok-note")
    print("after cancel:", pg.locator("#timetable tbody > tr:not(.ic-sub)").filter(has_text="Chemistry").inner_text().replace("\n", " | "))
    print("admin bell after own cancel (must have no class_cancelled_staff):", kinds(A))
    BT = tok("/auth/login", {"phone": "9100000006", "password": "pw1234"}); print("Beta teacher bell:", kinds(BT))

    # filters
    pg.locator("#timetable select").nth(2).select_option("cancelled"); pg.wait_for_timeout(600)
    print("status=cancelled rows:", pg.locator("#timetable tbody > tr:not(.ic-sub)").count())
    pg.locator("#timetable select").nth(2).select_option("")

    # tests
    pg.wait_for_selector("#tests tbody tr")
    print("tests:", [r.replace("\n", " ") for r in pg.locator("#tests tbody > tr:not(.ic-sub)").all_inner_texts()])
    q = pg.locator("#tests tbody > tr:not(.ic-sub)")
    q.filter(has_text="Weekly quiz").get_by_role("button", name="Delete").click(); pg.get_by_role("button", name="Yes, delete").click(); pg.wait_for_selector("#tests .ic-ok-note")
    print("deleted unattempted:", pg.locator("#tests .ic-ok-note").inner_text())
    q.filter(has_text="Unit 1").get_by_role("button", name="Delete").click(); pg.get_by_role("button", name="Yes, delete").click()
    pg.wait_for_selector(".ic-confirm:has-text('student attempt')")
    print("second confirm:", pg.locator(".ic-confirm").inner_text())
    pg.screenshot(path="/tmp/shots/b5_tests_second_confirm.png", full_page=True)
    pg.get_by_role("button", name="Delete the test and the results").click(); pg.wait_for_selector("#tests .ic-ok-note:has-text('result')")
    print("deleted attempted:", pg.locator("#tests .ic-ok-note").inner_text(), "| tests left:", pg.locator("#tests tbody > tr:not(.ic-sub)").count())
    print("empty state:", pg.locator("#tests .td-empty").inner_text())
    pg.screenshot(path="/tmp/shots/b5_desktop.png", full_page=True)

    # phone, dark mode
    m2 = br.new_context(viewport={"width": 390, "height": 900}, color_scheme="dark")
    m2.add_init_script(f"localStorage.setItem('wandor_token','{A}');localStorage.setItem('wandor_role','institute_admin');localStorage.setItem('wandor_theme','dark');")
    mp = m2.new_page(); mp.goto(BASE + "/institute/classes"); mp.wait_for_selector("#timetable tbody tr")
    mp.locator("#timetable tbody > tr:not(.ic-sub)").first.get_by_role("button", name="Attendance").click(); mp.wait_for_selector(".ic-roster")
    print("table scrolls inside its box on phone (should be False, rows are cards):", mp.evaluate("(()=>{const e=document.querySelector('#timetable .io-scroll');return e.scrollWidth>e.clientWidth})()"))
    print("theme attr:", mp.evaluate("document.documentElement.getAttribute('data-theme')"), "| 390px dark: page scrolls sideways?", mp.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"))
    mp.screenshot(path="/tmp/shots/b5_mobile_dark.png", full_page=True)
    br.close()
print("HTTP>=400 (excluding billing/me, a token-injection artifact):", [b for b in bad if b[2] != "/billing/me"])
