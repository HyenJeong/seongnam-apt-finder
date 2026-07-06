"""Streamlit AppTest로 app.py를 헤드리스 실행해 런타임 오류가 없는지 확인."""
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from streamlit.testing.v1 import AppTest

at = AppTest.from_file("app.py", default_timeout=30).run()

assert not at.exception, f"앱 실행 중 예외 발생: {at.exception}"
print("✅ 기본 실행: 예외 없음")
print(f"  타이틀: {at.title[0].value if at.title else '-'}")
print(f"  탭: {len(at.tabs)}개, 경고 배너: {len(at.warning)}개, "
      f"메트릭: {len(at.metric)}개, 표: {len(at.dataframe)}개")

# 2단계: 탭 2개(대출 진단 / 예산 역검색)와 역검색 표가 렌더되는지
assert len(at.tabs) == 2, f"탭이 2개여야 함 (현재 {len(at.tabs)})"
assert len(at.dataframe) >= 3, "대출표 2개 + 역검색 단지표 1개 이상이어야 함"
assert at.radio, "예산 역검색 탭의 매매/전세 라디오가 없음"
print("✅ 예산 역검색 탭: 라디오·단지 표 렌더 확인")

# 시나리오 1: 역검색을 '전세'로 바꿔 재실행
at.radio[0].set_value("전세").run()
assert not at.exception, f"전세 모드 전환 후 예외: {at.exception}"
print("✅ 역검색 전세 모드: 예외 없음")

# 시나리오 2: 슬라이더(예산) 값을 8억으로 바꿔 재실행
at.slider[0].set_value(8.0).run()
assert not at.exception, f"슬라이더 변경 후 예외: {at.exception}"
print("✅ 예산 8.0억으로 변경 후 재실행: 예외 없음")

print("\n모든 렌더 검증 통과.")
