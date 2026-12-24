"""Draws the landing page's still picture (shown without WebGL or with reduced motion) and its share picture.

    python docs/screenshots/landing.py http://127.0.0.1:8721

Needs Playwright and Chrome. Writes into tradeloft_server/web/landing/assets/.
"""
import io
import pathlib
import sys

from PIL import Image
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8721"
OUT = pathlib.Path(__file__).resolve().parents[2] / "tradeloft_server/web/landing/assets"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])

    def shot(w, h, css, scale):
        g = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale).new_page()
        g.goto(BASE + "/")
        g.wait_for_selector("html.shown")
        g.add_style_tag(content=css)
        g.wait_for_timeout(1500)
        im = Image.open(io.BytesIO(g.screenshot())).convert("RGB")
        g.close()
        return im

    still = shot(1440, 900, ".top, .say, .hint { display: none !important }", 2)
    still.crop((0, 760, 2880, 1640)).resize((1800, 550), Image.LANCZOS).save(OUT / "still.webp", quality=84, method=6)
    og = shot(1200, 630, ".top nav, .top .btn, .hint, .do { display: none !important } .top { padding: 26px 60px } .brand { font-size: 30px } "
              ".brand img { width: 44px; height: 44px } .hero .say { padding-top: 104px !important } h1 { font-size: 112px !important } .hero .say p { font-size: 25px !important; max-width: 760px !important }", 1)
    og.save(OUT / "og.jpg", quality=90)
    b.close()
print("still.webp and og.jpg written")
