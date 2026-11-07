"""C11: platform admin sees subscription / paid-to-us / student fees per institute and freelancer.
Seed first: python scripts/e2e/c11_seed.py (see README)."""
import os, httpx
from playwright.sync_api import sync_playwright
API = "http://localhost:8000"; BASE = "http://localhost:4173"; os.makedirs("/tmp/shots", exist_ok=True)
r = httpx.post(API + "/admin/login", json={"phone": "9000000001", "password": "pw1234"}); r.raise_for_status(); AD = r.json()["access_token"]
bad = []
def row(pg, name): return pg.locator("section:has(h2:has-text('Institutes and freelance teachers')) tr", has_text=name).first.inner_text().replace("\n", " | ")
with sync_playwright() as p:
    br = p.chromium.launch()
    for w, dark, tag in ((1280, False, "desktop"), (390, True, "390_dark")):
        c = br.new_context(viewport={"width": w, "height": 1000})
        c.add_init_script(f"localStorage.setItem('wandor_token','{AD}');localStorage.setItem('wandor_role','platform_admin');" + ("localStorage.setItem('wandor_theme','dark');" if dark else ""))
        pg = c.new_page()
        pg.on("response", lambda r: bad.append((r.status, r.url.replace(API, ""))) if r.status >= 400 else None)
        pg.on("console", lambda m: print("CONSOLE", m.type, m.text) if m.type == "error" else None)
        pg.goto(BASE + "/admin"); pg.wait_for_selector("text=Bright Minds")
        if tag == "desktop":
            for n in ("Bright Minds", "Sunrise Academy", "Quiet Institute", "Kiran Rao", "Zoya Ali"):
                print(n, "->", row(pg, n))
        print(tag, "page overflows sideways:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        pg.locator("h2:has-text('Institutes and freelance teachers')").scroll_into_view_if_needed()
        pg.screenshot(path=f"/tmp/shots/c11_{tag}.png", full_page=True); c.close()
    br.close()
print("HTTP >= 400:", bad)
