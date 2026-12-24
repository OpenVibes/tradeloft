"""Retake the README pictures from a demo server (`tradeloft demo`). Needs Playwright, Pillow and Chrome.

    python docs/screenshots/shoot.py http://127.0.0.1:8721 [portfolio,crypto,colours]
"""
import io
import json
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

BASE, OUT = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8721").rstrip("/"), Path(__file__).parent
WIDE = {"today": "today", "stock": "stock/TEJORA", "compare": "comparison/1", "market": "market", "picks": "picks", "page": "page/is-tejora-s-order-book-already-in-the-price", "watchlist": "watch", "agents": "agents", "portfolio": "portfolio", "crypto": "portfolio"}
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else {*WIDE, "colours"}
TO = {"stock": "[...document.querySelectorAll('h2')].find(h => h.textContent.startsWith('Six')).scrollIntoView(); scrollBy(0, -90)",
      "market": "[...document.querySelectorAll('h2')].find(h => h.textContent === 'Ripples').scrollIntoView(); scrollBy(0, -90)"}

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    c = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    r = c.request.post(f"{BASE}/api/v1/auth/login", data=json.dumps({"email": "demo@example.com", "password": "demo-password-1"}), headers={"Content-Type": "application/json", "X-Tradeloft": "1"})
    assert r.ok, r.text()
    for name, route in WIDE.items():
        if name not in ONLY:
            continue
        g = c.new_page()
        g.add_init_script(f"localStorage.ownpart = {'crypto' if name == 'crypto' else 'all'!r}")
        g.goto(f"{BASE}/app/#/{route}")
        g.wait_for_selector("#main h1")
        g.wait_for_timeout(1600)
        if name in TO:
            g.evaluate(TO[name])
            g.wait_for_timeout(500)
        if name == "crypto":      # the coins themselves are below the chart
            g.evaluate("scrollTo(0, 420)")
            g.wait_for_timeout(400)
        Image.open(io.BytesIO(g.screenshot())).convert("RGB").save(OUT / f"{name}.webp", quality=88, method=6)
        g.close()
    # the same page in the other colours, side by side
    half = []
    for theme, simple, route in (("white", "", "portfolio"), ("black", "1", "stock/TEJORA")) if "colours" in ONLY else ():
        d = b.new_context(viewport={"width": 1000, "height": 1250}, device_scale_factor=1.44)
        d.add_cookies(c.cookies())
        d.add_init_script(f"localStorage.theme = {theme!r}; localStorage.simple = {simple!r}")
        g = d.new_page()
        g.goto(f"{BASE}/app/#/{route}")
        g.wait_for_selector("#main h1")
        g.wait_for_timeout(1600)
        half.append(Image.open(io.BytesIO(g.screenshot())).convert("RGB"))
        d.close()
    if half:
        both = Image.new("RGB", (half[0].width * 2, half[0].height))
        for i, im in enumerate(half):
            both.paste(im, (i * im.width, 0))
        both.save(OUT / "colours.webp", quality=88, method=6)
    b.close()
