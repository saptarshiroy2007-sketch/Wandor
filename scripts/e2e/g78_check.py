"""Audit items 7 + 8: week grid + admin schedules a class; teacher writes to / answers a student.
Seed first: python scripts/e2e/g78_seed.py (DB /tmp/e2e78.db). Start API + vite preview in the SAME call. See README."""
import os, httpx
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright
API = "http://localhost:8000"; BASE = "http://localhost:4173"; os.makedirs("/tmp/shots", exist_ok=True)
def tok(path, body): r = httpx.post(API + path, json=body); r.raise_for_status(); return r.json()["access_token"]
A = tok("/auth/institute-login", {"phone": "9500000001", "password": "pw1234"})
TEACH = tok("/auth/login", {"phone": "9100000005", "password": "pw1234"})
STU = tok("/auth/student-login", {"phone": "9200000051", "password": "1234"})
H = lambda t: {"Authorization": "Bearer " + t}
kinds = lambda t: [x["kind"] for x in httpx.get(API + "/notifications", headers=H(t)).json()["items"]]
bad = []
def ctx(br, token, role, w=1280, h=1100, dark=False):
    c = br.new_context(viewport={"width": w, "height": h})
    c.add_init_script(f"localStorage.setItem('wandor_token','{token}');localStorage.setItem('wandor_role','{role}');" + ("localStorage.setItem('wandor_theme','dark');" if dark else ""))
    pg = c.new_page()
    pg.on("response", lambda r: bad.append((r.status, r.request.method, r.url.replace(API, ""))) if r.status >= 400 else None)
    pg.on("console", lambda m: print("CONSOLE", m.type, m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: print("PAGEERROR", e))
    return pg
with sync_playwright() as p:
    br = p.chromium.launch()
    # ---------- 8: week grid + schedule ----------
    pg = ctx(br, A, "institute_admin"); pg.goto(BASE + "/institute/classes"); pg.wait_for_selector(".ic-week")
    print("default view is the week grid; slots this week:", pg.locator(".ic-slot").count(), "| days:", pg.locator(".ic-day").count())
    pg.screenshot(path="/tmp/shots/g8_week.png", full_page=True)
    # schedule via the form
    pg.get_by_role("button", name="Schedule a class").click()
    pg.locator(".ic-sched select").first.select_option(label="Batch Alpha")
    print("teachers offered for Batch Alpha:", pg.locator(".ic-sched select").nth(1).locator("option").all_inner_texts())
    pg.locator(".ic-sched select").nth(1).select_option(label="Meera Iyer")
    pg.get_by_placeholder("e.g. Physics").fill("English")
    tomorrow = (datetime.now() + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0)
    pg.locator(".ic-sched input[type=datetime-local]").first.fill(tomorrow.strftime("%Y-%m-%dT%H:%M"))
    print("end auto-filled to +1h:", pg.locator(".ic-sched input[type=datetime-local]").nth(1).input_value())
    pg.get_by_role("button", name="Schedule class").click(); pg.wait_for_selector(".ic-ok-note")
    print("notice:", pg.locator(".ic-ok-note").first.inner_text())
    print("English slot now in the grid:", pg.locator(".ic-slot", has_text="English").count())
    print("student bell:", kinds(STU), "| teacher bell:", kinds(TEACH), "| admin bell (must not hear own action):", kinds(A))
    # wrong teacher for the batch is not offered; server also refuses
    pg.get_by_role("button", name="Schedule a class").click()
    pg.locator(".ic-sched select").first.select_option(label="Batch Beta")
    print("teachers offered for Batch Beta:", pg.locator(".ic-sched select").nth(1).locator("option").all_inner_texts())
    pg.get_by_role("button", name="Close").click()
    # open the new slot -> move it
    pg.locator(".ic-slot", has_text="English").click(); pg.wait_for_selector(".ic-detail")
    print("detail:", pg.locator(".ic-detail").inner_text().split("\n")[0])
    pg.get_by_role("button", name="Move").click(); pg.wait_for_selector(".ic-detail .ic-form")
    d2 = (datetime.now() + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    pg.locator(".ic-detail input[type=datetime-local]").first.fill(d2.strftime("%Y-%m-%dT%H:%M"))
    pg.locator(".ic-detail input[type=datetime-local]").nth(1).fill((d2 + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"))
    pg.get_by_role("button", name="Move class").click(); pg.wait_for_selector(".ic-ok-note")
    print("moved:", pg.locator(".ic-ok-note").first.inner_text())
    # next week / this week / list toggle
    pg.get_by_role("button", name="Next week").click(); pg.wait_for_timeout(500)
    print("next week slots:", pg.locator(".ic-slot").count()); pg.get_by_role("button", name="This week").click()
    pg.get_by_role("button", name="List").click(); pg.wait_for_selector("#timetable tbody tr")
    print("list view rows:", pg.locator("#timetable tbody > tr:not(.ic-sub)").count())
    # server refuses a teacher of another batch
    r = httpx.post(API + "/institute/classes", headers=H(A), json={"batch_id": httpx.get(API + "/institute/classes", headers=H(A)).json()[0]["batch_id"], "subject": "X",
        "start_time": (datetime.utcnow() + timedelta(days=3)).isoformat() + "Z", "end_time": (datetime.utcnow() + timedelta(days=3, hours=1)).isoformat() + "Z", "teacher_id": "00000000-0000-0000-0000-000000000000"})
    print("unknown teacher ->", r.status_code, r.json().get("detail"))
    # mobile dark
    pm = ctx(br, A, "institute_admin", 390, 900, True); pm.goto(BASE + "/institute/classes"); pm.wait_for_selector(".ic-week")
    print("390px sideways scroll:", pm.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"))
    pm.screenshot(path="/tmp/shots/g8_week_390_dark.png", full_page=True)

    # ---------- 7: student asks, teacher answers ----------
    r = httpx.post(API + "/students/me/inquiries", headers=H(STU), json={"body": "Please explain question 4 of the mechanics test"}); print("student inquiry:", r.status_code)
    pt = ctx(br, TEACH, "teacher"); pt.goto(BASE + "/"); pt.wait_for_selector("#messages")
    pt.locator("#messages").get_by_role("button", name="Reply to Chitra Sen").click()
    print("recipient switched to:", pt.locator("#pm-to").input_value(), "| student preselected:", pt.locator("#pm-student option:checked").inner_text())
    pt.locator("#pm-body").fill("Meet me after class and we will go through it.")
    print("hint:", pt.locator("#messages small[role=note]").inner_text())
    pt.get_by_role("button", name="Send message").click(); pt.wait_for_selector("#messages .td-note-ok")
    print("teacher sent list:", pt.locator("#messages .td-ann").first.inner_text().replace("\n", " | "))
    pt.screenshot(path="/tmp/shots/g7_teacher.png", full_page=True)
    print("student bell:", kinds(STU))
    ps = ctx(br, STU, "student", 390, 900, True); ps.goto(BASE + "/home"); ps.wait_for_selector("#contact")
    ps.locator("#contact").scroll_into_view_if_needed()
    print("student sees:", [t.replace("\n", " | ") for t in ps.locator("#contact ~ .card").all_inner_texts()][:3])
    print("student 390px sideways scroll:", ps.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"))
    ps.screenshot(path="/tmp/shots/g7_student_390_dark.png", full_page=True)
    br.close()
print("HTTP >= 400:", bad)
