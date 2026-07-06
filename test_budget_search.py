"""2단계 예산 역검색 로직 테스트.

핵심 검증 3가지:
  1) 최대 감당 집값/보증금 역산 — 대출한도가 집값에 따라 변하므로(LTV) 이진 탐색으로 역산
  2) 실거래 데이터 → 단지별 집계 (대표가 = 최근 거래 중앙값)
  3) 예산 필터 (가능/근접 판정) + 네이버 딥링크
"""
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pandas as pd

from loan_engine import Profile, summarize_purchase, summarize_jeonse, 억
from budget_search import (
    max_affordable_price, max_affordable_deposit,
    aggregate_complexes, filter_affordable, naver_link, area_bucket,
)

failures = []

def check(name, cond, detail=""):
    mark = "✅" if cond else "❌"
    print(f"  {mark} {name} {detail}")
    if not cond:
        failures.append(name)


# ── 1) 매매 최대 감당 집값 역산 ──────────────────────────
print("=" * 60)
print("[역산-매매] 현금 4억, 소득 7천만, 생애최초 (기대: 약 7.2~7.4억)")
p = Profile(cash=400_000_000, income=70_000_000, first_time=True, ownership="무주택")
mp = max_affordable_price(p)
print(f"  → 최대 감당 집값 = {mp/억:.2f}억")
check("범위", 7.0 * 억 < mp < 7.5 * 억, f"({mp/억:.2f}억)")

# 일관성: 역산된 가격에서는 현금이 충분하고, 3천만원 더 비싸면 부족해야 함
s_at = summarize_purchase(p, mp)
s_over = summarize_purchase(p, mp + 30_000_000)
check("역산가격에서 현금 충분", s_at["현금부족액"] == 0)
check("3천만원 초과 시 부족", s_over["현금부족액"] > 0)

# 신생아특례가 있으면 감당 집값이 커져야 함 (DSR 미적용 4억 한도)
p_baby = Profile(cash=400_000_000, income=70_000_000, first_time=True,
                 ownership="무주택", newborn=True)
mp_baby = max_affordable_price(p_baby)
print(f"  → 신생아특례 시 = {mp_baby/억:.2f}억")
check("신생아특례 > 일반", mp_baby > mp)

# ── 2) 전세 최대 감당 보증금 역산 ────────────────────────
print("=" * 60)
print("[역산-전세] 현금 3.5억, 무주택 (기대: 8.5억 = 현금 3.5 + SGI 5억)")
p = Profile(cash=350_000_000, income=70_000_000, ownership="무주택")
md = max_affordable_deposit(p)
print(f"  → 최대 감당 보증금 = {md/억:.2f}억")
check("8.5억 근사", abs(md - 8.5 * 억) < 10_000_000, f"({md/억:.2f}억)")

# ── 3) 단지 집계 ─────────────────────────────────────────
print("=" * 60)
print("[집계] 실거래 원본 → 단지·면적대별 대표가(중앙값)")
raw = pd.DataFrame([
    # 구, 법정동, 단지명, 전용면적, 거래금액(만원), 계약년, 계약월, 계약일, 건축년도
    {"구": "성남 수정구", "법정동": "태평동", "단지명": "진흥더블파크", "전용면적": "84.94",
     "거래금액(만원)": 72000, "계약년": "2026", "계약월": "4", "계약일": "10", "건축년도": "2005"},
    {"구": "성남 수정구", "법정동": "태평동", "단지명": "진흥더블파크", "전용면적": "84.94",
     "거래금액(만원)": 73000, "계약년": "2026", "계약월": "5", "계약일": "3", "건축년도": "2005"},
    {"구": "성남 수정구", "법정동": "태평동", "단지명": "진흥더블파크", "전용면적": "84.98",
     "거래금액(만원)": 74000, "계약년": "2026", "계약월": "6", "계약일": "21", "건축년도": "2005"},
    {"구": "성남 중원구", "법정동": "은행동", "단지명": "은행주공", "전용면적": "58.14",
     "거래금액(만원)": 74000, "계약년": "2026", "계약월": "6", "계약일": "2", "건축년도": "1987"},
])
agg = aggregate_complexes(raw)
print(agg.to_string(index=False))
check("단지 2개로 집계", len(agg) == 2)

jin = agg[agg["단지명"] == "진흥더블파크"].iloc[0]
check("거래건수 3", jin["거래건수"] == 3)
check("대표가=중앙값 7.3억", abs(jin["대표가(원)"] - 7.3 * 억) < 1_000_000)
check("최근계약 2026-06", jin["최근계약"] == "2026-06-21")
check("면적대 국민평형", jin["면적대"] == "60~84㎡")

eun = agg[agg["단지명"] == "은행주공"].iloc[0]
check("소형 면적대", eun["면적대"] == "~59㎡")

# ── 4) 예산 필터 (가능/근접) ─────────────────────────────
print("=" * 60)
print("[필터] 최대 7.3억: 7.2=가능, 7.5=근접(+5%이내), 8.0=제외")
budget = 7.3 * 억
test_agg = pd.DataFrame([
    {"단지명": "A", "대표가(원)": 7.2 * 억},
    {"단지명": "B", "대표가(원)": 7.5 * 억},
    {"단지명": "C", "대표가(원)": 8.0 * 억},
])
picked = filter_affordable(test_agg, budget)
check("2개 통과(A,B)", list(picked["단지명"]) == ["A", "B"])
check("A=가능", picked.iloc[0]["판정"] == "가능")
check("B=근접", picked.iloc[1]["판정"] == "근접")

# ── 5) 네이버 딥링크 / 면적대 ────────────────────────────
print("=" * 60)
link = naver_link("진흥더블파크", "태평동")
print(f"[링크] {link}")
check("네이버 검색 URL", link.startswith("https://new.land.naver.com/search"))
check("단지명 인코딩 포함", "%" in link and " " not in link)
check("면적대 경계 85", area_bucket(85.0) == "85㎡~")

# ── 결과 ─────────────────────────────────────────────────
print("=" * 60)
if failures:
    print(f"❌ 실패 {len(failures)}건: {failures}")
    sys.exit(1)
print("✅ 모든 테스트 통과")
