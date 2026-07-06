"""예산 역검색 탭을 캡처 — 2단계 기능 시연."""
import sys
from playwright.sync_api import sync_playwright

URL = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8502"
OUT = sys.argv[1] if len(sys.argv) > 1 else "_app_shot3.png"

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1500, "height": 1350},
                            device_scale_factor=2)
    page.goto(URL, wait_until="networkidle", timeout=60000)
    page.wait_for_selector("text=성남 아파트 탐색기", timeout=60000)

    # '예산 역검색' 탭 클릭 (캡션에도 같은 문구가 있어 role로 지정)
    page.get_by_role("tab", name="예산 역검색").click()
    page.wait_for_timeout(3000)  # 데이터 로드 + 렌더

    page.screenshot(path=OUT, full_page=True)
    browser.close()
    print(f"saved {OUT}")
