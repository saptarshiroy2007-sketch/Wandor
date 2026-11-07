import os, re, httpx
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright
API="http://localhost:8000"; BASE="http://localhost:4173"
os.makedirs("/tmp/shots", exist_ok=True)
bad=[]; cons=[]
def tok(path, body): r=httpx.post(API+path,json=body); r.raise_for_status(); return r.json()["access_token"]
T=tok("/auth/login",{"phone":"9100000002","password":"pw1234"})
S=tok("/auth/student-login",{"phone":"9200000010","password":"1234"})
P=tok("/auth/parent-login",{"student_phone":"9200000010","pin":"4321"})
A=tok("/auth/institute-login",{"phone":"9400000001","password":"pw1234"})
H=lambda t:{"Authorization":"Bearer "+t}
classes=httpx.get(API+"/classes",headers=H(T)).json(); classes.sort(key=lambda c:c["start_time"])
# real actions that create notifications
print("cancel", httpx.post(f"{API}/classes/{classes[0]['id']}/cancel",headers=H(T),json={"reason":"Teacher unwell"}).status_code)
ns=datetime.now(timezone.utc)+timedelta(days=5)
print("resched", httpx.post(f"{API}/classes/{classes[1]['id']}/reschedule",headers=H(T),json={"start_time":ns.isoformat(),"end_time":(ns+timedelta(hours=1)).isoformat(),"reason":"Exam clash"}).status_code)
print("announce", httpx.post(f"{API}/institute/announcements",headers=H(A),json={"title":"Diwali holiday","body":"Classes are closed from 10 to 14 November."}).status_code)
print("parent msg", httpx.post(f"{API}/parents/requests",headers=H(P),json={"kind":"message","body":"Can Chitra get the notes for the missed class?"}).status_code)

with sync_playwright() as p:
    br=p.chromium.launch()
    def ctx(token, role, w=1100, dark=False):
        c=br.new_context(viewport={"width":w,"height":900}); c.add_init_script(f"localStorage.setItem('wandor_token','{token}');localStorage.setItem('wandor_role','{role}');" + ("localStorage.setItem('wandor_theme','dark');" if dark else ""))
        pg=c.new_page()
        pg.on("response", lambda r: bad.append((r.status,r.request.method,r.url.replace(API,""))) if r.status>=400 else None)
        pg.on("console", lambda m: cons.append(m.text) if m.type=="error" and "status of 4" not in m.text else None)
        return pg
    bell=lambda pg: pg.locator("button[aria-haspopup=dialog]:visible").first
    # ---- student ----
    pg=ctx(S,"student"); pg.goto(BASE+"/home"); pg.wait_for_timeout(1500)
    print("student bell label:", bell(pg).get_attribute("aria-label"))
    bell(pg).click(); pg.wait_for_selector(".notif-item"); pg.screenshot(path="/tmp/shots/n1_student_panel.png")
    items=[t.replace("\n"," | ") for t in pg.locator(".notif-item").all_inner_texts()]; print("student items:", items)
    pg.locator(".notif-item",has_text="Class cancelled").click(); pg.wait_for_timeout(600)
    print("student after click url:", pg.url.replace(BASE,""), "| panel closed:", pg.locator(".notif-panel").count()==0, "| bell:", bell(pg).get_attribute("aria-label"))
    bell(pg).click(); pg.wait_for_selector(".notif-item"); print("unread left in panel:", pg.locator(".notif-item.unread").count())
    pg.get_by_role("button",name="Mark all read").click(); pg.wait_for_timeout(500)
    print("after mark all -> bell:", bell(pg).get_attribute("aria-label"), "| unread rows:", pg.locator(".notif-item.unread").count())
    pg.keyboard.press("Escape"); print("escape closes:", pg.locator(".notif-panel").count()==0)
    pg.reload(); pg.wait_for_timeout(1200); print("after reload bell:", bell(pg).get_attribute("aria-label"))
    # ---- parent on a phone, dark mode ----
    pg=ctx(P,"parent",390,dark=True); pg.goto(BASE+"/parent"); pg.wait_for_timeout(1500)
    print("parent bell label:", bell(pg).get_attribute("aria-label"))
    bell(pg).click(); pg.wait_for_selector(".notif-item"); pg.screenshot(path="/tmp/shots/n2_parent_mobile_dark.png")
    print("parent items:", [t.split("\n")[0] for t in pg.locator(".notif-item").all_inner_texts()])
    print("390px horizontal overflow:", pg.evaluate("document.documentElement.scrollWidth>window.innerWidth"))
    box=pg.locator(".notif-panel").bounding_box(); print("panel within viewport:", box["x"]>=0 and box["x"]+box["width"]<=390)
    pg.locator(".notif-item",has_text="replied").count()
    # ---- admin ----
    pg=ctx(A,"institute_admin"); pg.goto(BASE+"/institute"); pg.wait_for_timeout(1500)
    print("admin bell:", bell(pg).get_attribute("aria-label")); bell(pg).click(); pg.wait_for_selector(".notif-item")
    print("admin items:", [t.split("\n")[0] for t in pg.locator(".notif-item").all_inner_texts()]); pg.screenshot(path="/tmp/shots/n3_admin_panel.png")
    pg.locator(".notif-item",has_text="New parent").click(); pg.wait_for_timeout(600); print("admin click ->", pg.url.replace(BASE,""))
    # ---- institute teacher ----
    pg=ctx(T,"teacher"); pg.goto(BASE+"/"); pg.wait_for_timeout(1500)
    print("teacher bell:", bell(pg).get_attribute("aria-label")); bell(pg).click(); pg.wait_for_selector(".notif-item")
    print("teacher items:", [t.split("\n")[0] for t in pg.locator(".notif-item").all_inner_texts()])
    br.close()
print("HTTP>=400:", bad); print("CONSOLE errors:", cons)
