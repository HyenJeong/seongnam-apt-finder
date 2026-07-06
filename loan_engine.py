"""
대출 룰엔진 (1단계) — 화면(UI)과 분리된 순수 계산 로직.

이 파일은 "프로필(현금·소득·자격 등) + 집값/보증금"을 받아
매매/전세 각각의 대출 가능액·정책대출 자격·월상환액·필요현금을 계산한다.

핵심 원칙: 규제 수치는 모두 아래 CONFIG(설정 표)에 모아둔다.
           규제가 바뀌면 CONFIG만 고치면 되고, 계산 함수는 손대지 않는다.

기준 시점: 2026-07 (검증값, 설계문서 부록 A 참조)
"""

from dataclasses import dataclass, field
from typing import Optional


# ══════════════════════════════════════════════════════════
#  CONFIG — 규제 설정 표 (2026-07 기준). 규제 바뀌면 여기만 수정.
# ══════════════════════════════════════════════════════════
CONFIG = {
    "as_of": "2026-07",

    # 규제지역 여부 (법정동코드 앞 5자리). 성남 3구는 규제지역.
    "regulated_areas": {
        "41131": "성남 수정구",
        "41133": "성남 중원구",
        "41135": "성남 분당구",
    },

    # 규제지역 LTV (담보인정비율)
    "ltv": {
        "생애최초": 0.70,     # DTI 미적용
        "서민실수요": 0.60,    # 부부합산 소득 9천만↓ + 주택 8억↓ + 무주택세대주 모두 충족
        "무주택_일반": 0.40,
        "유주택": 0.00,        # (기존주택 처분조건부 예외 있음)
    },
    "서민실수요_소득상한": 90_000_000,   # 부부합산
    "서민실수요_주택상한": 800_000_000,

    # 주담대 한도 캡 (시가 15억 이하 주택)
    "loan_cap": 600_000_000,

    # DSR (총부채원리금상환비율)
    "dsr_limit": 0.40,               # 은행권
    "stress_rate_add": 0.030,        # 수도권 규제지역 스트레스 금리 가산 (3.0%p)

    # 기본 가정값 (사용자가 UI에서 바꿀 수 있음)
    "default_mortgage_rate": 0.042,  # 실제 주담대 금리 가정 (연 4.2%)
    "default_years": 30,             # 대출 만기(년)

    # 정책대출 (매매)
    "policy_loans": {
        "디딤돌": {
            "주택상한": 500_000_000,           # 일반
            "주택상한_신혼_2자녀": 600_000_000,
            "소득상한": 60_000_000,
            "소득상한_신혼_생초": 85_000_000,
            "한도_일반": 200_000_000,
            "한도_신혼": 320_000_000,
            "금리": (0.0285, 0.0415),
            "dsr적용": False,
        },
        "보금자리론": {
            "주택상한": 600_000_000,
            "소득상한": 70_000_000,
            "소득상한_신혼": 85_000_000,
            "한도": 360_000_000,
            "금리": (0.0390, 0.0420),
            "dsr적용": False,
        },
        "신생아특례": {
            "주택상한": 900_000_000,
            "면적상한_㎡": 85,
            "소득상한": 130_000_000,        # 부부합산
            "소득상한_맞벌이": 200_000_000,
            "순자산상한": 488_000_000,
            "한도": 400_000_000,
            "금리": (0.016, 0.033),
            "ltv": 0.70,
            "dsr적용": False,
        },
    },

    # 전세대출 보증기관
    "jeonse_guarantors": {
        "HUG/HF": {"보증금상한": 700_000_000, "한도_무주택": 400_000_000},
        "SGI서울보증": {"보증금상한": None, "한도_무주택": 500_000_000},  # 아파트 상한 없음
    },
    "jeonse_ltv": 0.80,   # 보증금의 80% 이내

    # 전세 정책대출(버팀목류) — 보증금 상한 (성남 7~8억엔 전부 걸림)
    "jeonse_policy_deposit_cap": {
        "일반 버팀목": 300_000_000,
        "신혼 버팀목": 400_000_000,
        "청년 버팀목": 300_000_000,
        "신생아 버팀목": 500_000_000,
    },

    # 취득세 (1주택 유상매매)
    "취득세_생애최초_감면": 2_000_000,   # 12억 이하 주택 최대 감면
}

억 = 100_000_000
만원 = 10_000


# ══════════════════════════════════════════════════════════
#  프로필 (사용자 입력)
# ══════════════════════════════════════════════════════════
@dataclass
class Profile:
    cash: int = 400_000_000            # 보유 현금 (원)
    income: int = 70_000_000           # 연소득 (부부라면 합산, 원)
    married: bool = False              # 혼인(부부합산) 여부
    existing_annual_debt: int = 0      # 기존 대출의 연간 원리금상환액 (원)
    ownership: str = "무주택"          # "무주택" | "유주택"
    first_time: bool = True            # 생애최초 매수
    newborn: bool = False              # 대출접수일 기준 2년 내 출산·입양
    net_assets: int = 0                # 순자산 (신생아특례 자격 판정용, 원)
    dual_income: bool = False          # 맞벌이 (신생아특례 소득상한 판정용)
    special: Optional[str] = None      # "신혼" | "청년" | None (전세 정책대출용)
    mortgage_rate: float = CONFIG["default_mortgage_rate"]
    years: int = CONFIG["default_years"]


# ══════════════════════════════════════════════════════════
#  기초 계산 함수
# ══════════════════════════════════════════════════════════
def monthly_payment(principal, annual_rate, years):
    """원리금균등 상환 시 월 상환액. (원)"""
    n = years * 12
    if principal <= 0:
        return 0.0
    if annual_rate == 0:
        return principal / n
    i = annual_rate / 12
    return principal * (i * (1 + i) ** n) / ((1 + i) ** n - 1)


def principal_from_payment(pay, annual_rate, years):
    """월 상환액 pay를 감당할 수 있는 최대 원금. (monthly_payment의 역함수)"""
    n = years * 12
    if pay <= 0:
        return 0.0
    if annual_rate == 0:
        return pay * n
    i = annual_rate / 12
    return pay * ((1 + i) ** n - 1) / (i * (1 + i) ** n)


def dsr_limit_principal(profile):
    """DSR 40% 규정으로 빌릴 수 있는 최대 원금.
    한도 산정에는 '스트레스 금리(실제금리+3.0%p)'를 적용한다.
    """
    stress_rate = profile.mortgage_rate + CONFIG["stress_rate_add"]
    annual_budget = profile.income * CONFIG["dsr_limit"] - profile.existing_annual_debt
    if annual_budget <= 0:
        return 0.0
    monthly_budget = annual_budget / 12
    return principal_from_payment(monthly_budget, stress_rate, profile.years)


def pick_ltv(profile, house_price):
    """프로필·집값에 맞는 규제지역 LTV 비율과 그 사유를 고른다."""
    ltv = CONFIG["ltv"]
    if profile.ownership == "유주택":
        return ltv["유주택"], "유주택자 (규제지역 0%)"
    if profile.first_time:
        return ltv["생애최초"], "생애최초 70%"
    # 서민·실수요자 요건
    if (profile.income <= CONFIG["서민실수요_소득상한"]
            and house_price <= CONFIG["서민실수요_주택상한"]):
        return ltv["서민실수요"], "서민·실수요자 60%"
    return ltv["무주택_일반"], "무주택 일반 40%"


def acquisition_tax(house_price, first_time=False):
    """유상매매 1주택 취득세(지방교육세 포함 근사). (원)
    6~9억 구간 세율 = (가액(억)×2/3 − 3)% . 6억 이하 1%.
    """
    p_eok = house_price / 억
    if p_eok <= 6:
        rate = 0.01
    elif p_eok <= 9:
        rate = (p_eok * 2 / 3 - 3) / 100
    else:
        rate = 0.03
    tax = house_price * rate
    edu = tax * 0.10           # 지방교육세 근사
    total = tax + edu
    if first_time and house_price <= 1_200_000_000:
        total = max(0, total - CONFIG["취득세_생애최초_감면"])
    return round(total)


# ══════════════════════════════════════════════════════════
#  매매 진단
# ══════════════════════════════════════════════════════════
def diagnose_purchase(profile, house_price):
    """매매 시나리오: 일반 주담대 + 정책대출 3종을 각각 진단해 리스트로 반환."""
    options = []
    pl = CONFIG["policy_loans"]

    # ── 1) 일반 은행 주담대 (LTV·DSR·6억캡의 최솟값) ──
    ltv_rate, ltv_reason = pick_ltv(profile, house_price)
    ltv_cap = house_price * ltv_rate
    dsr_cap = dsr_limit_principal(profile)
    hard_cap = CONFIG["loan_cap"]
    limit = min(ltv_cap, dsr_cap, hard_cap)
    binding = _binding_reason(ltv_cap, dsr_cap, hard_cap)
    options.append({
        "이름": "은행 주담대",
        "가능": limit > 0,
        "한도": round(limit),
        "금리": profile.mortgage_rate,
        "월상환액": round(monthly_payment(limit, profile.mortgage_rate, profile.years)),
        "설명": f"{ltv_reason} · 제약={binding}",
    })

    # ── 2) 디딤돌 ──
    소득상한 = pl["디딤돌"]["소득상한_신혼_생초"] if (profile.first_time or profile.special == "신혼") else pl["디딤돌"]["소득상한"]
    주택상한 = pl["디딤돌"]["주택상한_신혼_2자녀"] if profile.special == "신혼" else pl["디딤돌"]["주택상한"]
    ok = (profile.ownership == "무주택" and house_price <= 주택상한 and profile.income <= 소득상한)
    한도 = min(pl["디딤돌"]["한도_신혼"] if profile.special == "신혼" else pl["디딤돌"]["한도_일반"],
              house_price * 0.70)
    options.append(_policy_option("디딤돌", ok, 한도 if ok else 0, pl["디딤돌"]["금리"], profile,
                                  fail=f"주택가 {주택상한//억}억↓·소득 {소득상한//만원}만↓ 요건"))

    # ── 3) 보금자리론 ──
    소득상한 = pl["보금자리론"]["소득상한_신혼"] if profile.special == "신혼" else pl["보금자리론"]["소득상한"]
    ok = (profile.ownership == "무주택" and house_price <= pl["보금자리론"]["주택상한"]
          and profile.income <= 소득상한)
    한도 = min(pl["보금자리론"]["한도"], house_price * 0.70)
    options.append(_policy_option("보금자리론", ok, 한도 if ok else 0, pl["보금자리론"]["금리"], profile,
                                  fail=f"주택가 {pl['보금자리론']['주택상한']//억}억↓·소득 {소득상한//만원}만↓ 요건"))

    # ── 4) 신생아 특례 (7~8억에 유일하게 가능, DSR 미적용) ──
    sn = pl["신생아특례"]
    소득상한 = sn["소득상한_맞벌이"] if profile.dual_income else sn["소득상한"]
    ok = (profile.newborn and profile.ownership == "무주택"
          and house_price <= sn["주택상한"]
          and profile.income <= 소득상한
          and (profile.net_assets == 0 or profile.net_assets <= sn["순자산상한"]))
    한도 = min(sn["한도"], house_price * sn["ltv"])   # DSR 미적용
    options.append(_policy_option("신생아특례", ok, 한도 if ok else 0, sn["금리"], profile,
                                  fail="2년내 출산·주택 9억↓·85㎡↓·소득/자산 요건"))

    return options


def _policy_option(name, ok, limit, rate_range, profile, fail=""):
    rate = rate_range[0]  # 최저금리 가정 (실제는 소득·만기별)
    return {
        "이름": name,
        "가능": bool(ok),
        "한도": round(limit),
        "금리": rate,
        "월상환액": round(monthly_payment(limit, rate, profile.years)) if ok else 0,
        "설명": ("✅ 자격 충족 (금리 우대 시 최저 기준)" if ok else f"❌ 불가 — {fail}"),
    }


def _binding_reason(ltv, dsr, cap):
    m = min(ltv, dsr, cap)
    if m == dsr:
        return "DSR"
    if m == ltv:
        return "LTV"
    return "6억캡"


# ══════════════════════════════════════════════════════════
#  전세 진단
# ══════════════════════════════════════════════════════════
def diagnose_jeonse(profile, deposit):
    """전세 시나리오: 보증기관별 대출 가능액 + 정책대출 자격 배제 판정."""
    options = []
    ltv_amount = deposit * CONFIG["jeonse_ltv"]

    for name, g in CONFIG["jeonse_guarantors"].items():
        cap_ok = (g["보증금상한"] is None) or (deposit <= g["보증금상한"])
        한도 = g["한도_무주택"] if profile.ownership == "무주택" else 200_000_000
        limit = min(ltv_amount, 한도) if cap_ok else 0
        # 무주택 전세대출은 현재 DSR 미적용
        options.append({
            "이름": name,
            "가능": cap_ok and limit > 0,
            "한도": round(limit),
            "설명": ("보증금 상한 없음(아파트)" if g["보증금상한"] is None
                    else f"보증금 {g['보증금상한']//억}억↓ 대상")
                   + (" · 무주택 DSR 미적용" if profile.ownership == "무주택" else " · 1주택자 이자분 DSR 반영"),
        })

    # 정책 전세대출(버팀목류) 자격 배제 판정
    excluded = []
    for name, cap in CONFIG["jeonse_policy_deposit_cap"].items():
        if deposit > cap:
            excluded.append(f"{name}(보증금 {cap//억}억↓)")
    options.append({
        "이름": "버팀목류 정책대출",
        "가능": False,
        "한도": 0,
        "설명": "❌ 모두 불가 — 보증금 상한 초과: " + ", ".join(excluded),
    })
    return options


# ══════════════════════════════════════════════════════════
#  종합 (예산·필요현금 계산)
# ══════════════════════════════════════════════════════════
def summarize_purchase(profile, house_price):
    """가장 유리한 매매 대출을 골라 총예산·필요현금을 계산."""
    options = diagnose_purchase(profile, house_price)
    usable = [o for o in options if o["가능"]]
    best = max(usable, key=lambda o: o["한도"]) if usable else None
    loan = best["한도"] if best else 0
    tax = acquisition_tax(house_price, profile.first_time)
    total_budget = profile.cash + loan
    need_cash = house_price + tax - loan
    return {
        "options": options,
        "best": best,
        "취득세": tax,
        "총예산(현금+대출)": total_budget,
        "필요현금(집값+취득세-대출)": need_cash,
        "현금부족액": max(0, need_cash - profile.cash),
    }


def summarize_jeonse(profile, deposit):
    options = diagnose_jeonse(profile, deposit)
    usable = [o for o in options if o["가능"]]
    best = max(usable, key=lambda o: o["한도"]) if usable else None
    loan = best["한도"] if best else 0
    return {
        "options": options,
        "best": best,
        "전세대출": loan,
        "필요현금(보증금-대출)": deposit - loan,
        "현금부족액": max(0, (deposit - loan) - profile.cash),
    }
