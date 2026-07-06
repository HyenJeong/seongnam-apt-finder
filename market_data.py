"""국토교통부 실거래가 데이터 모듈 (2단계).

역할:
  1) 매매/전세 실거래가 API 호출 + XML 파싱  (step0_fetch.py를 모듈화·확장)
  2) 월 단위 로컬 CSV 캐시 — 같은 달을 다시 안 불러 일 호출한도(1만회) 절약
  3) API 키가 없으면 '샘플 데이터'로 폴백 — 키 발급 전에도 앱 전체 기능 체험 가능

법적 원칙(설계문서 12장): 실거래가(공공 데이터)만 저장한다. 호가/매물은 저장하지 않는다.
"""
import os
import datetime as dt
from pathlib import Path

import defusedxml.ElementTree as ET  # 외부 XML은 XXE 공격 방어 파서로 파싱

import requests
import pandas as pd

# 성남시 법정동코드(앞 5자리). 인접지역 확장 시 여기에 코드만 추가.
LAWD_CODES = {
    "성남 수정구": "41131",
    "성남 중원구": "41133",
    "성남 분당구": "41135",
}

SALE_URL = "http://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
RENT_URL = "http://apis.data.go.kr/1613000/RTMSDataSvcAptRent/getRTMSDataSvcAptRent"

CACHE_DIR = Path(__file__).parent / "data" / "cache"


class ApiError(RuntimeError):
    """공공데이터포털이 XML 본문에 담아 보내는 오류 (키 미등록·한도 초과 등)."""


# ══════════════════════════════════════════════════════════
#  XML 파싱
# ══════════════════════════════════════════════════════════
def _root_or_raise(content):
    root = ET.fromstring(content)
    # 정상 응답: resultCode 00/000. 게이트웨이 오류: returnReasonCode + returnAuthMsg.
    code = root.findtext(".//resultCode")
    if code is not None and code not in ("00", "000"):
        raise ApiError(f"[{code}] {root.findtext('.//resultMsg')}")
    reason = root.findtext(".//returnReasonCode")
    if reason is not None and reason.strip() not in ("", "00", "000"):
        raise ApiError(f"[{reason.strip()}] {root.findtext('.//returnAuthMsg')}")
    return root


def _text(item, tag):
    v = item.findtext(tag)
    return v.strip() if v else ""


def _amount(item, tag):
    return _text(item, tag).replace(",", "")


def parse_sale_xml(content):
    """매매 실거래 XML → 행(dict) 목록."""
    root = _root_or_raise(content)
    return [{
        "단지명": _text(i, "aptNm"),
        "전용면적": _text(i, "excluUseAr"),
        "층": _text(i, "floor"),
        "거래금액(만원)": _amount(i, "dealAmount"),
        "계약년": _text(i, "dealYear"),
        "계약월": _text(i, "dealMonth"),
        "계약일": _text(i, "dealDay"),
        "법정동": _text(i, "umdNm"),
        "건축년도": _text(i, "buildYear"),
    } for i in root.findall(".//item")]


def parse_rent_xml(content):
    """전월세 실거래 XML → 행 목록. 보증금을 '거래금액(만원)' 칼럼에 담아
    매매와 같은 스키마로 맞춘다(집계·필터 로직 공용). 전세 = 월세(만원) 0."""
    root = _root_or_raise(content)
    return [{
        "단지명": _text(i, "aptNm"),
        "전용면적": _text(i, "excluUseAr"),
        "층": _text(i, "floor"),
        "거래금액(만원)": _amount(i, "deposit"),
        "월세(만원)": _amount(i, "monthlyRent") or "0",
        "계약년": _text(i, "dealYear"),
        "계약월": _text(i, "dealMonth"),
        "계약일": _text(i, "dealDay"),
        "법정동": _text(i, "umdNm"),
        "건축년도": _text(i, "buildYear"),
    } for i in root.findall(".//item")]


# ══════════════════════════════════════════════════════════
#  API 호출 + 월 단위 캐시
# ══════════════════════════════════════════════════════════
def recent_months(n):
    today = dt.date.today()
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append(f"{y}{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def fetch_month(kind, lawd_cd, deal_ymd, key):
    """한 지역·한 달치 실거래를 API로 요청. kind = '매매' | '전세'."""
    url = SALE_URL if kind == "매매" else RENT_URL
    resp = requests.get(url, params={
        "serviceKey": key, "LAWD_CD": lawd_cd, "DEAL_YMD": deal_ymd,
        "numOfRows": "1000", "pageNo": "1",
    }, timeout=20)
    resp.raise_for_status()
    parse = parse_sale_xml if kind == "매매" else parse_rent_xml
    return parse(resp.content)


def load_trades(kind="매매", months=6, key=None, use_cache=True):
    """성남 3구의 최근 n개월 실거래를 DataFrame으로.

    반환: (DataFrame, 출처 설명 문자열)
    키가 없으면 샘플 데이터로 폴백한다.
    """
    key = key or os.environ.get("DATA_GO_KR_KEY", "")
    if not key:
        return sample_data(kind), "⚠️ 샘플 데이터 — API 키가 없어 가상의 예시 거래를 표시 중 (SETUP_가이드.md 4장)"

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    frames = []
    current_ym = recent_months(1)[0]
    for gu, code in LAWD_CODES.items():
        for ymd in recent_months(months):
            cache_file = CACHE_DIR / f"{kind}_{code}_{ymd}.csv"
            # 이번 달은 신고가 계속 쌓이므로 캐시하지 않고 항상 새로 받는다
            if use_cache and ymd != current_ym and cache_file.exists():
                df = pd.read_csv(cache_file, dtype=str)
            else:
                rows = fetch_month(kind, code, ymd, key)
                df = pd.DataFrame(rows)
                if ymd != current_ym:
                    df.to_csv(cache_file, index=False, encoding="utf-8-sig")
            if not df.empty:
                df["구"] = gu
                frames.append(df)
    if not frames:
        raise ApiError("데이터가 비어 있습니다. 키·네트워크를 확인하세요.")
    out = pd.concat(frames, ignore_index=True)
    if kind == "전세":
        out = out[pd.to_numeric(out["월세(만원)"], errors="coerce").fillna(0) == 0]
    return out, f"국토부 실거래가 API · 최근 {months}개월 (신고 지연으로 최근 4~6주는 불완전)"


# ══════════════════════════════════════════════════════════
#  샘플 데이터 (API 키 발급 전 데모용 — 가격은 가상, 시세감만 반영)
# ══════════════════════════════════════════════════════════
def _rows(gu, dong, apt, area, build, deals):
    """deals = [(만원, 층, 년, 월, 일), ...]"""
    return [{
        "구": gu, "법정동": dong, "단지명": apt, "전용면적": str(area),
        "건축년도": str(build), "거래금액(만원)": str(price), "층": str(fl),
        "계약년": str(y), "계약월": str(m), "계약일": str(d), "월세(만원)": "0",
    } for price, fl, y, m, d in deals]


def sample_data(kind="매매"):
    """가상의 예시 거래 (설계문서 3-3장의 시세감 기반). 실제 거래가 아님!"""
    if kind == "매매":
        rows = (
            _rows("성남 수정구", "태평동", "가온마을(샘플)", 84.94, 2005,
                  [(72000, 12, 2026, 4, 10), (73000, 7, 2026, 5, 3), (74000, 15, 2026, 6, 21)])
            + _rows("성남 수정구", "신흥동", "한빛타운(샘플)", 84.98, 2020,
                    [(105000, 20, 2026, 5, 18), (108000, 11, 2026, 6, 7)])
            + _rows("성남 수정구", "창곡동", "미리내마을(샘플)", 84.95, 2015,
                    [(110000, 9, 2026, 4, 25), (113000, 18, 2026, 6, 12)])
            + _rows("성남 중원구", "은행동", "돌단풍주공(샘플)", 58.14, 1987,
                    [(73000, 5, 2026, 5, 9), (74500, 3, 2026, 6, 2)])
            + _rows("성남 중원구", "상대원동", "달빛단지(샘플)", 59.76, 1995,
                    [(48000, 8, 2026, 4, 14), (49500, 12, 2026, 6, 19)])
            + _rows("성남 중원구", "도촌동", "숲속마을(샘플)", 84.83, 2007,
                    [(67000, 10, 2026, 5, 27), (68500, 6, 2026, 6, 15)])
            + _rows("성남 분당구", "정자동", "강마을(샘플)", 35.28, 1995,
                    [(70000, 14, 2026, 5, 5), (72000, 9, 2026, 6, 23)])
            + _rows("성남 분당구", "서현동", "들마을(샘플)", 59.82, 1992,
                    [(102000, 7, 2026, 4, 30), (105000, 13, 2026, 6, 9)])
            + _rows("성남 분당구", "수내동", "산들마을(샘플)", 84.79, 1993,
                    [(145000, 11, 2026, 5, 21), (150000, 5, 2026, 6, 28)])
        )
    else:  # 전세
        rows = (
            _rows("성남 분당구", "정자동", "강변마을(샘플)", 84.75, 2004,
                  [(80000, 10, 2026, 5, 14), (82000, 17, 2026, 6, 20)])
            + _rows("성남 분당구", "수내동", "산들마을(샘플)", 84.79, 1993,
                    [(75000, 8, 2026, 4, 22), (76000, 12, 2026, 6, 5)])
            + _rows("성남 분당구", "서현동", "들마을(샘플)", 59.82, 1992,
                    [(55000, 6, 2026, 5, 30)])
            + _rows("성남 분당구", "백현동", "달빛마을(샘플)", 84.46, 2009,
                    [(90000, 15, 2026, 6, 11)])
            + _rows("성남 수정구", "창곡동", "미리내마을(샘플)", 84.95, 2015,
                    [(70000, 9, 2026, 5, 8), (71000, 20, 2026, 6, 17)])
            + _rows("성남 수정구", "신흥동", "한빛타운(샘플)", 84.98, 2020,
                    [(65000, 14, 2026, 4, 19), (66000, 7, 2026, 6, 25)])
            + _rows("성남 중원구", "도촌동", "숲속마을(샘플)", 84.83, 2007,
                    [(45000, 11, 2026, 5, 16), (46000, 4, 2026, 6, 8)])
        )
    return pd.DataFrame(rows)
