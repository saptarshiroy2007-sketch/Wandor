"""B7: institute teacher's announcements list shows the admin's notices, labelled, without Delete.
Seed first: python scripts/e2e/notifications_seed.py (see README)."""
import os, httpx
from playwright.sync_api import sync_playwright
API="http://localhost:8000"; BASE="http://localhost:4173"; os.makedirs("/tmp/shots", exist_ok=True)
def tok(path, body): r=httpx.post(API+path,json=body); r.raise_for_status(); return r.json()["access_token"]
T=tok("/auth/login",{"phone":"9100000002","password":"pw1234"}); A=tok("/auth/institute-login",{"phone":"9400000001","password":"pw1234"})
H=lambda t:{"Authorization":"Bearer "+t}
batch=httpx.get(API+"/batches",headers=H(T)).json()[0]["id"]
print("admin posts all-batches notice:", httpx.post(API+"/institute/announcements",headers=H(A),json={"title":"Fee day moved","body":"Now on the 7th."}).status_code)
print("teacher posts own notice:", httpx.post(API+"/announcements",headers=H(T),json={"title":"Bring calculators","body":"Friday test","batch_id":batch}).status_code)
bad=[]
with sync_playwright() as p:
    br=p.chromium.launch(); c=br.new_context(viewport={"width":1100,"height":1000})
    c.add_init_script(f"localStorage.setItem('wandor_token','{T}');localStorage.setItem('wandor_role','teacher');")
    pg=c.new_page(); pg.on("response", lambda r: bad.append((r.status,r.url.replace(API,""))) if r.status>=400 else None)
    pg.goto(BASE+"/"); pg.wait_for_selector(".td-ann")
    rows=pg.locator(".td-ann")
    for i in range(rows.count()):
        r=rows.nth(i); print("row:", r.locator("strong").inner_text(), "| admin label:", "From your institute admin" in r.inner_text(), "| has Delete:", r.get_by_role("button",name="Delete").count()==1)
    pg.locator(".td-ann").first.locator("xpath=ancestor::article").screenshot(path="/tmp/shots/b7_teacher_announcements.png")
    br.close()
print("HTTP>=400 (excluding billing/me, a token-injection artifact):", [b for b in bad if b[1]!="/billing/me"])
