"""
성남 아파트 탐색 웹앱 (1~2단계)

실행:  streamlit run app.py

탭 구성:
  💰 대출 진단   — 같은 예산으로 매매 vs 전세 비교 (1단계)
  🔍 예산 역검색 — 내 프로필로 감당 가능한 최대 금액을 역산하고,
                  그 예산으로 갈 수 있는 성남 단지를 실거래가에서 찾기 (2단계)
"""
import streamlit as st
import pandas as pd

from loan_engine import (
    Profile, CONFIG, 억, 만원,
    summarize_purchase, summarize_jeonse,
)
from budget_search import (
    max_affordable_price, max_affordable_deposit,
    aggregate_complexes, filter_affordable, naver_link,
)
from market_data import load_trades, ApiError


# ── 표시용 포맷 함수 ──
def won_to_eok(x):
    return f"{x/억:.2f}억"

def won_to_manwon(x):
    return f"{round(x/만원):,}만원"


st.set_page_config(page_title="성남 아파트 탐색", page_icon="🏠", layout="wide")
st.title("🏠 성남 아파트 탐색기")
st.caption(f"대출 진단 + 예산 역검색 · 규제 기준: {CONFIG['as_of']} (설계문서 부록 A)")


# ══════════════════════════════════════════════
#  사이드바 — 프로필 입력 (파라미터화)
# ══════════════════════════════════════════════
with st.sidebar:
    st.header("내 정보 입력")

    budget_eok = st.slider("예산 (집값 또는 전세보증금)", 3.0, 15.0, 7.5, 0.1, format="%.1f억",
                           help="'대출 진단' 탭에서 사용. '예산 역검색' 탭은 프로필로 최대 금액을 역산합니다.")
    budget = int(budget_eok * 억)

    cash_eok = st.number_input("보유 현금 (억)", 0.0, 20.0, 4.0, 0.1)
    cash = int(cash_eok * 억)

    married = st.checkbox("혼인 (소득 부부합산)", value=False)
    income_label = "부부합산 연소득 (만원)" if married else "연소득 (만원)"
    income_man = st.number_input(income_label, 0, 30000, 7000, 100)
    income = income_man * 만원

    ownership = st.selectbox("주택 보유", ["무주택", "유주택"], index=0)
    first_time = st.checkbox("생애최초 매수", value=True, disabled=(ownership == "유주택"))

    with st.expander("정책대출 자격 (선택)"):
        newborn = st.checkbox("2년 내 출산·입양 (신생아 특례)", value=False)
        dual_income = st.checkbox("맞벌이", value=married)
        net_assets_eok = st.number_input("순자산 (억, 0이면 미판정)", 0.0, 20.0, 0.0, 0.1)
        special = st.selectbox("특례 유형 (전세)", ["없음", "신혼", "청년"], index=0)

    with st.expander("대출 조건 (선택)"):
        rate_pct = st.slider("주담대 금리 (연 %)", 2.0, 7.0, 4.2, 0.1)
        years = st.slider("대출 만기 (년)", 10, 40, 30, 5)
        existing_man = st.number_input("기존 대출 연간 상환액 (만원)", 0, 20000, 0, 100)

    profile = Profile(
        cash=cash, income=income, married=married,
        existing_annual_debt=existing_man * 만원,
        ownership=ownership, first_time=(first_time and ownership == "무주택"),
        newborn=newborn, net_assets=int(net_assets_eok * 억), dual_income=dual_income,
        special=(None if special == "없음" else special),
        mortgage_rate=rate_pct / 100, years=years,
    )


# ══════════════════════════════════════════════
#  규제 경고 (성남 = 규제지역 + 토지거래허가구역)
# ══════════════════════════════════════════════
st.warning(
    "⚠️ **성남 3구(분당·수정·중원)는 조정대상지역·투기과열지구·토지거래허가구역**입니다 "
    "(~2026.12.31, 연장 가능). **매수 시 구청 허가 + 2년 실거주 의무 → 전세 끼고 매수(갭투자) 불가.** "
    "즉 실입주 가능한 현금 구조여야 합니다."
)


# ── 표를 예쁘게 만드는 헬퍼 ──
def options_to_df(options, show_rate=True):
    rows = []
    for o in options:
        row = {
            "대출": o["이름"],
            "가능": "✅" if o["가능"] else "❌",
            "한도": won_to_eok(o["한도"]) if o["한도"] else "-",
        }
        if show_rate and "금리" in o:
            row["금리"] = f"{o['금리']*100:.2f}%" if o["가능"] else "-"
            row["월상환액"] = won_to_manwon(o["월상환액"]) if o.get("월상환액") else "-"
        row["설명"] = o["설명"]
        rows.append(row)
    return pd.DataFrame(rows)


@st.cache_data(ttl=3600, show_spinner="실거래가 데이터를 불러오는 중...")
def cached_trades(kind):
    """실거래 데이터 로드 (1시간 캐시). 키 없으면 샘플 데이터."""
    return load_trades(kind)


tab_diag, tab_search = st.tabs(["💰 대출 진단", "🔍 예산 역검색"])


# ══════════════════════════════════════════════
#  탭 1 — 대출 진단 (1단계)
# ══════════════════════════════════════════════
with tab_diag:
    col_buy, col_rent = st.columns(2)

    with col_buy:
        st.subheader(f"🔑 매매 — 집값 {budget_eok:.1f}억")
        s = summarize_purchase(profile, budget)
        best = s["best"]

        c1, c2, c3 = st.columns(3)
        c1.metric("최대 대출", won_to_eok(best["한도"]) if best else "0억",
                  help=best["이름"] if best else None)
        c2.metric("총 예산(현금+대출)", won_to_eok(s["총예산(현금+대출)"]))
        c3.metric("취득세", won_to_manwon(s["취득세"]))

        need = s["필요현금(집값+취득세-대출)"]
        short = s["현금부족액"]
        if short > 0:
            st.error(f"필요 현금 **{won_to_eok(need)}** > 보유 현금 {won_to_eok(profile.cash)} "
                     f"→ **{won_to_eok(short)} 부족** 😢")
        else:
            st.success(f"필요 현금 **{won_to_eok(need)}** ≤ 보유 현금 {won_to_eok(profile.cash)} → 가능 👍")

        st.dataframe(options_to_df(s["options"]), hide_index=True, width="stretch")
        st.caption("※ '최선'은 한도가 가장 큰 대출 기준. 신생아특례는 금리가 크게 낮으니 월상환액도 함께 보세요.")

    with col_rent:
        st.subheader(f"🏘️ 전세 — 보증금 {budget_eok:.1f}억")
        s = summarize_jeonse(profile, budget)
        best = s["best"]

        c1, c2 = st.columns(2)
        c1.metric("최대 전세대출", won_to_eok(best["한도"]) if best else "0억",
                  help=best["이름"] if best else None)
        c2.metric("필요 현금(보증금-대출)", won_to_eok(s["필요현금(보증금-대출)"]))

        short = s["현금부족액"]
        if short > 0:
            st.error(f"필요 현금 **{won_to_eok(s['필요현금(보증금-대출)'])}** > 보유 현금 "
                     f"{won_to_eok(profile.cash)} → **{won_to_eok(short)} 부족** 😢")
        else:
            st.success(f"필요 현금 **{won_to_eok(s['필요현금(보증금-대출)'])}** ≤ 보유 현금 "
                       f"{won_to_eok(profile.cash)} → 가능 👍")

        st.dataframe(options_to_df(s["options"], show_rate=False),
                     hide_index=True, width="stretch")
        st.caption("※ 7억 초과 전세는 SGI서울보증만 가능(아파트). 정책 전세대출(버팀목류)은 보증금 상한에 걸려 성남 7~8억엔 불가.")


# ══════════════════════════════════════════════
#  탭 2 — 예산 역검색 (2단계, 대표 기능)
# ══════════════════════════════════════════════
with tab_search:
    mode = st.radio("어떻게 들어갈까요?", ["매매", "전세"], horizontal=True)

    # 1) 프로필 → 최대 감당 금액 역산 (예산 슬라이더와 무관하게 프로필만으로 계산)
    if mode == "매매":
        max_amt = max_affordable_price(profile)
        s_max = summarize_purchase(profile, max_amt) if max_amt else None
        best_name = s_max["best"]["이름"] if s_max and s_max["best"] else "-"
        loan_amt = s_max["best"]["한도"] if s_max and s_max["best"] else 0
        c1, c2, c3 = st.columns(3)
        c1.metric("최대 감당 집값", won_to_eok(max_amt), help="취득세까지 포함해 역산")
        c2.metric("이때 대출", f"{won_to_eok(loan_amt)} ({best_name})")
        c3.metric("보유 현금", won_to_eok(profile.cash))
    else:
        max_amt = max_affordable_deposit(profile)
        s_max = summarize_jeonse(profile, max_amt) if max_amt else None
        loan_amt = s_max["전세대출"] if s_max else 0
        c1, c2, c3 = st.columns(3)
        c1.metric("최대 감당 보증금", won_to_eok(max_amt))
        c2.metric("이때 전세대출", won_to_eok(loan_amt),
                  help=s_max["best"]["이름"] if s_max and s_max["best"] else None)
        c3.metric("보유 현금", won_to_eok(profile.cash))

    if max_amt <= 0:
        st.error("현재 프로필로는 감당 가능한 금액이 없습니다. 현금·소득 입력을 확인해 주세요.")
        st.stop()

    # 2) 실거래가 로드 → 단지 집계
    try:
        raw, source = cached_trades(mode)
    except ApiError as e:
        st.error(f"실거래가 API 오류: {e}")
        st.stop()
    except Exception as e:
        st.error(f"데이터 로드 실패: {e}")
        st.stop()

    if source.startswith("⚠️"):
        st.info(source)
    else:
        st.caption(f"출처: {source}")

    agg = aggregate_complexes(raw)

    # 3) 필터 (지역·면적대)
    f1, f2 = st.columns(2)
    gu_sel = f1.multiselect("지역", sorted(agg["구"].unique()),
                            default=sorted(agg["구"].unique()))
    area_sel = f2.multiselect("면적대", ["~59㎡", "60~84㎡", "85㎡~"],
                              default=["~59㎡", "60~84㎡", "85㎡~"])
    agg = agg[agg["구"].isin(gu_sel) & agg["면적대"].isin(area_sel)]

    # 4) 예산 이내(+5% 근접) 단지만
    picked = filter_affordable(agg, max_amt)

    st.subheader(f"🏠 갈 수 있는 단지 — {len(picked)}곳 "
                 f"(예산 {won_to_eok(max_amt)}, +5% 근접 포함)")
    if picked.empty:
        st.info("조건에 맞는 단지가 없습니다. 필터를 넓히거나 프로필(현금·소득)을 조정해 보세요.")
    else:
        show = picked.copy()
        show["대표가"] = show["대표가(원)"].apply(won_to_eok)
        show["최신가"] = show["최신가(원)"].apply(won_to_eok)
        show["네이버"] = show.apply(
            lambda r: naver_link(r["단지명"], r["법정동"]), axis=1)
        show = show[["판정", "구", "법정동", "단지명", "면적대", "전용면적",
                     "대표가", "최신가", "거래건수", "최근계약", "건축년도", "네이버"]]
        st.dataframe(
            show, hide_index=True, width="stretch",
            column_config={
                "네이버": st.column_config.LinkColumn("매물 보기", display_text="네이버 ↗"),
                "전용면적": st.column_config.NumberColumn(format="%.1f㎡"),
            },
        )
        st.caption("※ 대표가 = 최근 거래 중앙값, 최신가 = 가장 최근 계약. "
                   "'근접'은 예산 초과 ~ +5% 이내 단지. 매물·호가는 저장하지 않으며 네이버 링크로만 확인합니다.")

    with st.expander("ℹ️ 실거래가 데이터 주의사항"):
        st.markdown("""
- 실거래가는 **계약 후 30일 이내 신고** 제도라 **최근 4~6주 데이터는 불완전**합니다.
- 소액 임대차·비의무관리 소형 단지는 누락될 수 있습니다.
- 표시 가격은 '체결된 계약'이지 지금 나온 매물의 호가가 아닙니다 → 실제 매물은 네이버 링크에서 확인하세요.
""")


st.divider()
with st.expander("ℹ️ 계산 근거와 주의사항"):
    st.markdown(f"""
- **매매 최대 대출** = min(LTV 한도, 6억 캡, DSR 한도). 신생아특례 해당 시 DSR 미적용으로 min(집값×70%, 4억).
- **LTV**: 생애최초 70% · 서민실수요(소득 9천만↓+집값 8억↓) 60% · 무주택 일반 40% · 유주택 0%.
- **DSR**: 은행 40%, 한도 계산에 스트레스 금리(실제금리 + 3.0%p) 적용.
- **전세**: 보증금의 80% 이내 & 보증기관 한도(HUG/HF 4억, SGI 5억). 무주택은 DSR 미적용.
- **최대 감당 금액 역산**: "필요현금 ≤ 보유현금"을 만족하는 최대 금액을 이진 탐색으로 찾음 (매매는 취득세 포함).
- ⚠️ 규제·금리는 자주 바뀝니다. 기준 시점 **{CONFIG['as_of']}**. 실제 대출은 은행·기금 상담으로 확정하세요.
- ⚠️ 이 도구는 참고용 추정입니다. 세금·부대비용(중개보수·이사 등)은 별도.
""")
