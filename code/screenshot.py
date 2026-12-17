"""Re-take screenshot.png of the Monday screen with every scrollable table expanded.
Needs: pip install playwright && playwright install chromium"""
import os, sys
from playwright.sync_api import sync_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with sync_playwright() as p:
    exe = sys.argv[1] if len(sys.argv) > 1 else None
    b = p.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("file://" + os.path.join(ROOT, "monday_screen.html"))
    pg.add_style_tag(content=".scroll{max-height:none!important;overflow:visible!important}")
    pg.wait_for_timeout(400)
    pg.screenshot(path=os.path.join(ROOT, "screenshot.png"), full_page=True)
    b.close()
print("wrote screenshot.png")
