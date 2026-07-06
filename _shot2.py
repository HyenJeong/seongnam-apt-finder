"""신생아 특례 체크 시나리오를 캡처 — 개인 맞춤 진단 시연."""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8501"
OUT = sys.argv[1] if len(sys.argv) > 1 else "_app_shot2.png"

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1500, "height": 1350},
                            device_scale_factor=2)
    page.goto(URL, wait_until="networkidle", timeout=60000)
    page.wait_for_selector("text=성남 아파트 대출 진단기", timeout=60000)

    # 사이드바의 '정책대출 자격 (선택)' 확장 열기
    page.get_by_text("정책대출 자격").click()
    page.wait_for_timeout(800)
    # '2년 내 출산·입양' 체크
    page.get_by_text("2년 내 출산").click()
    page.wait_for_timeout(2500)  # Streamlit 재실행 + 렌더

    page.screenshot(path=OUT, full_page=True)
    browser.close()
    print(f"saved {OUT}")
