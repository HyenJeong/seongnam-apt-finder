"""2단계: 예산 역검색 — 화면(UI)과 분리된 순수 로직.

설계문서 6장의 "총예산 = 현금 + 최대대출액"은 사실 고정값이 아니다.
대출 한도가 집값에 따라 변하기 때문(LTV = 집값 × 비율, 정책대출 주택가 상한 등).
그래서 "이 프로필로 감당 가능한 최대 집값"을 이진 탐색으로 역산한다.

  감당 가능(집값 P) ⇔ 필요현금(P + 취득세 - 최적대출) ≤ 보유현금

필요현금은 P가 커질수록 늘고(대출은 집값의 70% 이하만 늘어남),
정책대출 상한(예: 신생아특례 9억)을 넘는 순간 대출이 줄어 더 크게 늘어난다.
→ "가능/불가"의 경계가 하나뿐이므로 이진 탐색이 안전하다.
"""
from urllib.parse import quote

import pandas as pd

from loan_engine import summarize_purchase, summarize_jeonse

억 = 100_000_000


# ══════════════════════════════════════════════════════════
#  최대 감당 금액 역산 (이진 탐색)
# ══════════════════════════════════════════════════════════
def _bisect_max(affordable, lo, hi, steps=60):
    """affordable(금액)이 True인 최대 금액을 [lo, hi]에서 이진 탐색."""
    if not affordable(lo):
        return 0
    for _ in range(steps):
        mid = (lo + hi) // 2
        if affordable(mid):
            lo = mid
        else:
            hi = mid
    return lo // 1_000_000 * 1_000_000   # 백만원 단위 절사


def max_affordable_price(profile, lo=50_000_000, hi=50 * 억):
    """매매: 취득세까지 포함해 현금이 모자라지 않는 최대 집값. (원)"""
    def affordable(price):
        return summarize_purchase(profile, price)["현금부족액"] == 0
    return _bisect_max(affordable, lo, hi)


def max_affordable_deposit(profile, lo=50_000_000, hi=50 * 억):
    """전세: 보증금 - 전세대출이 보유현금 이내인 최대 보증금. (원)"""
    def affordable(deposit):
        return summarize_jeonse(profile, deposit)["현금부족액"] == 0
    return _bisect_max(affordable, lo, hi)


# ══════════════════════════════════════════════════════════
#  실거래 데이터 → 단지별 집계
# ══════════════════════════════════════════════════════════
def area_bucket(area_m2):
    """전용면적(㎡) → 면적대 라벨."""
    a = float(area_m2)
    if a < 60:
        return "~59㎡"
    if a < 85:
        return "60~84㎡"
    return "85㎡~"


def aggregate_complexes(raw):
    """실거래 원본(1행=1거래) → 단지·면적대별 요약(1행=1단지·면적대).

    대표가 = 최근 거래들의 '중앙값'.
    (최신 1건은 저층·급매 등 특이 거래일 수 있어 중앙값이 안정적.
     최신 거래가는 '최근계약' 날짜와 함께 참고용으로 별도 제공.)
    """
    df = raw.copy()
    df["전용면적"] = pd.to_numeric(df["전용면적"], errors="coerce")
    df["거래금액(만원)"] = pd.to_numeric(df["거래금액(만원)"], errors="coerce")
    df = df.dropna(subset=["전용면적", "거래금액(만원)"])
    df["면적대"] = df["전용면적"].apply(area_bucket)
    df["계약일자"] = df.apply(
        lambda r: f"{int(r['계약년'])}-{int(r['계약월']):02d}-{int(r['계약일']):02d}", axis=1)

    df = df.sort_values("계약일자")
    g = df.groupby(["구", "법정동", "단지명", "면적대"], as_index=False).agg(
        전용면적=("전용면적", "max"),
        거래건수=("거래금액(만원)", "size"),
        대표가_만원=("거래금액(만원)", "median"),
        최신가_만원=("거래금액(만원)", "last"),   # 계약일자 정렬 후 마지막 = 최신 거래
        최근계약=("계약일자", "max"),
        건축년도=("건축년도", "first"),
    )
    g["대표가(원)"] = (g["대표가_만원"] * 10_000).round().astype("int64")
    g["최신가(원)"] = (g["최신가_만원"] * 10_000).round().astype("int64")
    return g.drop(columns=["대표가_만원", "최신가_만원"]).sort_values(
        "대표가(원)").reset_index(drop=True)


# ══════════════════════════════════════════════════════════
#  예산 필터 + 네이버 딥링크
# ══════════════════════════════════════════════════════════
def filter_affordable(complexes, budget, tolerance=0.05):
    """대표가 ≤ 예산이면 '가능', 예산 초과 ~ +tolerance 이내면 '근접', 그 밖은 제외."""
    out = complexes[complexes["대표가(원)"] <= budget * (1 + tolerance)].copy()
    out["판정"] = out["대표가(원)"].apply(lambda v: "가능" if v <= budget else "근접")
    return out.sort_values("대표가(원)").reset_index(drop=True)


def naver_link(complex_name, dong=""):
    """네이버부동산 검색 딥링크. (매물은 저장하지 않고 링크로만 연결 — 설계 원칙 3)"""
    query = quote(f"{dong} {complex_name}".strip())
    return f"https://new.land.naver.com/search?query={query}"
