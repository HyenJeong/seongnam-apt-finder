"""로컬에서 실행 중인 Streamlit 앱을 시스템 Chrome으로 열어 스크린샷 저장."""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8501"
OUT = sys.argv[1] if len(sys.argv) > 1 else "_app_shot.png"

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1500, "height": 1350},
                            device_scale_factor=2)
    page.goto(URL, wait_until="networkidle", timeout=60000)
    # Streamlit이 그려질 때까지 대기
    page.wait_for_selector("text=성남 아파트 대출 진단기", timeout=60000)
    page.wait_for_selector("text=매매", timeout=60000)
    page.wait_for_timeout(2500)  # 표·메트릭 렌더 여유
    page.screenshot(path=OUT, full_page=True)
    browser.close()
    print(f"saved {OUT}")
