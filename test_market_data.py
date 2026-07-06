"""market_data 모듈 테스트 — 네트워크 없이 XML 파싱·샘플 데이터만 검증."""
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from market_data import parse_sale_xml, parse_rent_xml, ApiError, sample_data

failures = []

def check(name, cond, detail=""):
    mark = "✅" if cond else "❌"
    print(f"  {mark} {name} {detail}")
    if not cond:
        failures.append(name)


# ── 1) 매매 XML 파싱 ─────────────────────────────────────
SALE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>
<body><items>
<item><aptNm>진흥더블파크</aptNm><excluUseAr>84.94</excluUseAr><floor>12</floor>
<dealAmount>73,000</dealAmount><dealYear>2026</dealYear><dealMonth>6</dealMonth>
<dealDay>21</dealDay><umdNm>태평동</umdNm><buildYear>2005</buildYear></item>
<item><aptNm>은행주공</aptNm><excluUseAr>58.14</excluUseAr><floor>5</floor>
<dealAmount>74,000</dealAmount><dealYear>2026</dealYear><dealMonth>6</dealMonth>
<dealDay>2</dealDay><umdNm>은행동</umdNm><buildYear>1987</buildYear></item>
</items></body></response>"""

print("=" * 60)
print("[매매 XML 파싱]")
rows = parse_sale_xml(SALE_XML.encode("utf-8"))
check("2건 파싱", len(rows) == 2)
check("단지명", rows[0]["단지명"] == "진흥더블파크")
check("쉼표 제거된 금액", rows[0]["거래금액(만원)"] == "73000")
check("법정동", rows[1]["법정동"] == "은행동")

# ── 2) 전월세 XML 파싱 (전세 = 월세 0) ──────────────────
RENT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>
<body><items>
<item><aptNm>파크뷰</aptNm><excluUseAr>84.75</excluUseAr><floor>10</floor>
<deposit>80,000</deposit><monthlyRent>0</monthlyRent><dealYear>2026</dealYear>
<dealMonth>5</dealMonth><dealDay>14</dealDay><umdNm>정자동</umdNm><buildYear>2004</buildYear></item>
<item><aptNm>파크뷰</aptNm><excluUseAr>84.75</excluUseAr><floor>3</floor>
<deposit>30,000</deposit><monthlyRent>120</monthlyRent><dealYear>2026</dealYear>
<dealMonth>5</dealMonth><dealDay>2</dealDay><umdNm>정자동</umdNm><buildYear>2004</buildYear></item>
</items></body></response>"""

print("=" * 60)
print("[전월세 XML 파싱]")
rows = parse_rent_xml(RENT_XML.encode("utf-8"))
check("2건 파싱", len(rows) == 2)
check("보증금이 거래금액 칼럼으로", rows[0]["거래금액(만원)"] == "80000")
check("월세 칼럼", rows[0]["월세(만원)"] == "0" and rows[1]["월세(만원)"] == "120")

# ── 3) API 오류 XML → 예외 ──────────────────────────────
ERROR_XML = """<?xml version="1.0" encoding="UTF-8"?>
<OpenAPI_ServiceResponse><cmmMsgHeader>
<returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg>
<returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"""

print("=" * 60)
print("[오류 XML → ApiError 예외]")
try:
    parse_sale_xml(ERROR_XML.encode("utf-8"))
    check("예외 발생", False, "(예외가 안 남)")
except ApiError as e:
    check("예외 발생", True, f"({e})")

# ── 4) 샘플 데이터 (키 없이 데모 모드) ───────────────────
print("=" * 60)
print("[샘플 데이터]")
need_cols = {"구", "법정동", "단지명", "전용면적", "거래금액(만원)",
             "계약년", "계약월", "계약일", "건축년도"}

sale = sample_data("매매")
check("매매 15건 이상", len(sale) >= 15, f"({len(sale)}건)")
check("필수 칼럼", need_cols.issubset(sale.columns), f"{need_cols - set(sale.columns)}")
check("성남 3구만", set(sale["구"]) <= {"성남 분당구", "성남 수정구", "성남 중원구"})
prices_eok = sale["거래금액(만원)"].astype(int) / 10000
check("가격대 3~30억", prices_eok.between(3, 30).all())

rent = sample_data("전세")
check("전세 10건 이상", len(rent) >= 10, f"({len(rent)}건)")
check("월세 칼럼 존재", "월세(만원)" in rent.columns)
check("전세만(월세=0)", (rent["월세(만원)"].astype(int) == 0).all())

# ── 결과 ─────────────────────────────────────────────────
print("=" * 60)
if failures:
    print(f"❌ 실패 {len(failures)}건: {failures}")
    sys.exit(1)
print("✅ 모든 테스트 통과")
