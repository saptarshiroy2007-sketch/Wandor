import re, json
from playwright.sync_api import sync_playwright
BASE="http://localhost:4173"
os.makedirs("/tmp/shots", exist_ok=True)
bad=[]; cons=[]; dialogs=[]
def run(role):
    pass
with sync_playwright() as p:
    br=p.chromium.launch()
    def ctx(w=1100):
        c=br.new_context(viewport={"width":w,"height":900}); pg=c.new_page()
        pg.on("response", lambda r: bad.append((r.status, r.request.method, r.url.replace("http://localhost:8000",""))) if r.status>=400 else None)
        pg.on("console", lambda m: cons.append(m.text) if m.type=="error" and "status of 4" not in m.text else None)
        pg.on("dialog", lambda d: (dialogs.append(d.message[:110]), d.accept()))
        return pg
    # ---------- A. freelancer ----------
    pg=ctx(); pg.goto(BASE+"/login"); pg.fill('[aria-label=Phone]',"9100000001"); pg.fill('[aria-label=Password]',"pw1234"); pg.click('button:has-text("Log in")')
    pg.wait_for_url(re.compile(r".*/$")); pg.goto(BASE+"/students"); pg.wait_for_selector("text=Asha Roy")
    card=pg.locator(".card",has_text="Asha Roy").first
    card.get_by_role("button",name="Edit").click()
    card.get_by_label("Name", exact=True).fill("Asha Roy-Sharma"); card.get_by_label("Phone", exact=True).fill("9200000099")
    card.get_by_label("Parent phone").fill(""); card.get_by_label("Batch", exact=True).select_option(label="Class 10")
    pg.screenshot(path="/tmp/shots/a1_edit_open.png")
    card.get_by_role("button",name="Save").click(); pg.wait_for_selector("text=Student updated.")
    pg.wait_for_selector("text=Asha Roy-Sharma"); row=pg.locator(".card",has_text="Asha Roy-Sharma").first
    print("A edit ->", row.inner_text().replace("\n"," | ")[:120])
    # duplicate phone -> inline error
    row.get_by_role("button",name="Edit").click(); row.get_by_label("Phone", exact=True).fill("9200000002"); row.get_by_role("button",name="Save").click()
    pg.wait_for_selector("text=already exists"); print("A dup phone error shown:", row.locator(".error").inner_text())
    pg.screenshot(path="/tmp/shots/a2_edit_error.png"); row.get_by_role("button",name="Cancel").click()
    # batches
    pg.get_by_role("button",name=re.compile("Rename or delete batches")).click()
    bm=pg.locator('[aria-label="Manage batches"]'); pg.screenshot(path="/tmp/shots/a3_batches.png")
    bm.locator(".row",has_text="Class 9").get_by_role("button",name="Rename").click()
    bm.get_by_label("Batch name").fill("Class 9 - Morning"); bm.get_by_role("button",name="Save").click()
    bm.get_by_text("Class 9 - Morning").wait_for(); print("A batch renamed")
    bm.locator(".row",has_text="Has Classes").get_by_role("button",name="Delete").click()
    bm.locator(".error").wait_for(); print("A batch delete blocked:", bm.locator(".error").inner_text())
    pg.screenshot(path="/tmp/shots/a4_batch_blocked.png")
    bm.locator(".row",has_text="Class 10").get_by_role("button",name="Delete").click(); pg.wait_for_timeout(800)
    print("A batch Class 10 deleted; remaining:", [t.strip() for t in bm.locator(".row span").all_inner_texts()])
    print("A student now:", pg.locator(".card",has_text="Bikram Das").first.inner_text().replace("\n"," | ")[:80])
    # tests
    pg.goto(BASE+"/create-test"); pg.wait_for_selector("text=Existing tests")
    pg.locator(".card",has_text="Unit Test (no attempts)").get_by_role("button",name="Delete").click(); pg.wait_for_selector('text=Deleted "Unit Test (no attempts)"')
    print("A test w/o attempts deleted")
    pg.locator(".card",has_text="Chapter Test (attempted)").get_by_role("button",name="Delete").click(); pg.wait_for_selector('text=Deleted "Chapter Test (attempted)"')
    print("A attempted test deleted after 2nd confirm; list:", pg.locator("text=No tests created yet.").count()==1)
    pg.screenshot(path="/tmp/shots/a5_tests.png")
    # mobile overflow
    pg2=ctx(390); pg2.goto(BASE+"/login"); pg2.fill('[aria-label=Phone]',"9100000001"); pg2.fill('[aria-label=Password]',"pw1234"); pg2.click('button:has-text("Log in")'); pg2.wait_for_url(re.compile(r".*/$"))
    pg2.goto(BASE+"/students"); pg2.wait_for_selector("text=Bikram Das"); pg2.locator(".card",has_text="Bikram Das").first.get_by_role("button",name="Edit").click()
    pg2.get_by_role("button",name=re.compile("Rename or delete batches")).click()
    ov=pg2.evaluate("document.documentElement.scrollWidth>window.innerWidth"); print("A 390px horizontal overflow:",ov); pg2.screenshot(path="/tmp/shots/a6_mobile.png")
    # ---------- B. institute teacher ----------
    pg=ctx(); pg.goto(BASE+"/login"); pg.fill('[aria-label=Phone]',"9100000002"); pg.fill('[aria-label=Password]',"pw1234"); pg.click('button:has-text("Log in")'); pg.wait_for_url(re.compile(r".*/$"))
    pg.goto(BASE+"/students"); pg.wait_for_selector("text=Chitra Sen"); c=pg.locator(".card",has_text="Chitra Sen").first
    c.get_by_role("button",name="Edit").click()
    print("B fields shown -> phone input:",c.get_by_label("Phone", exact=True).count(),"batch select:",c.get_by_label("Batch", exact=True).count(),"| hint:", "Phone and batch are changed" in c.inner_text())
    c.get_by_label("Name", exact=True).fill("Chitra Sen-Roy"); c.get_by_label("Parent phone").fill("9300000010"); pg.screenshot(path="/tmp/shots/b1_inst_teacher_edit.png")
    c.get_by_role("button",name="Save").click(); pg.wait_for_selector("text=Student updated."); pg.wait_for_selector("text=Chitra Sen-Roy"); print("B edit saved")
    print("B no batch-manager button:", pg.get_by_role("button",name=re.compile("Rename or delete batches")).count()==0)
    # ---------- C. institute admin ----------
    pg=ctx(); pg.goto(BASE+"/institute-login"); pg.fill('input[type=tel], input[aria-label=Phone]',"9400000001"); pg.fill('input[type=password]',"pw1234"); pg.click('button[type=submit]')
    pg.wait_for_url(re.compile(r".*/institute$")); pg.wait_for_selector("text=Batch Alpha")
    bm=pg.locator('[aria-label="Manage batches"]'); bm.scroll_into_view_if_needed()
    bm.locator(".row",has_text="Batch Beta").get_by_role("button",name="Rename").click(); bm.get_by_label("Batch name").fill("Batch Gamma"); bm.get_by_role("button",name="Save").click()
    bm.get_by_text("Batch Gamma").wait_for(); print("C admin renamed Beta->Gamma")
    pg.screenshot(path="/tmp/shots/c1_admin_batches.png")
    bm.locator(".row",has_text="Batch Gamma").get_by_role("button",name="Delete").click(); pg.wait_for_timeout(800)
    print("C admin batches left:", [t.strip() for t in bm.locator(".row span").all_inner_texts()])
    br.close()
print("DIALOGS:"); [print("  -",d) for d in dialogs]
print("HTTP>=400:", bad); print("CONSOLE errors:", cons)
