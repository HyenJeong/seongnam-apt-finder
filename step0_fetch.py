"""
0단계: 국토교통부 실거래가 API로 성남시 아파트 실거래가를 불러와 표로 보여준다.

이 파일이 하는 일 (아주 단순):
  1) 공공데이터포털에서 발급받은 서비스키를 읽는다
  2) 성남 3개 구(수정/중원/분당)의 최근 몇 달치 매매 실거래가를 API로 요청한다
  3) 받은 XML을 표(pandas DataFrame)로 정리해서 화면에 출력한다

실행 전 준비물:
  - 파이썬 설치
  - pip install requests pandas
  - 환경변수 DATA_GO_KR_KEY 에 본인 서비스키를 넣거나, 아래 SERVICE_KEY에 직접 붙여넣기
  - 자세한 준비는 SETUP_가이드.md 참고

실행:
  python step0_fetch.py
"""

import os
import sys
import datetime as dt
import defusedxml.ElementTree as ET  # 외부 XML은 XXE 공격 방어 파서로 파싱

import requests
import pandas as pd

# Windows 콘솔에서 한글이 깨지지 않도록 출력 인코딩을 UTF-8로 맞춘다
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


# ── 설정 ───────────────────────────────────────────────
# 서비스키: 환경변수에서 먼저 찾고, 없으면 아래 문자열을 사용한다.
# (환경변수 쓰는 걸 권장 — 키가 코드에 남지 않아 안전)
SERVICE_KEY = os.environ.get("DATA_GO_KR_KEY", "여기에_본인_서비스키_붙여넣기")

# 성남시 법정동코드(앞 5자리). 인접지역을 넓히려면 여기에 코드만 추가하면 된다.
LAWD_CODES = {
    "성남 수정구": "41131",
    "성남 중원구": "41133",
    "성남 분당구": "41135",
}

# 매매 실거래가 API 엔드포인트 (2024년 개편된 현행 주소)
API_URL = "http://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"

# 최근 몇 개월을 가져올지 (신고 지연 때문에 최근 1~2달은 불완전할 수 있음)
MONTHS_BACK = 3
# ───────────────────────────────────────────────────────


def recent_months(n):
    """오늘 기준 최근 n개월의 'YYYYMM' 문자열 목록을 만든다."""
    today = dt.date.today()
    result = []
    y, m = today.year, today.month
    for _ in range(n):
        result.append(f"{y}{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return result


def fetch_one(lawd_cd, deal_ymd):
    """한 지역(lawd_cd)의 한 달(deal_ymd) 매매 실거래를 API로 요청해 행 목록으로 돌려준다."""
    params = {
        "serviceKey": SERVICE_KEY,
        "LAWD_CD": lawd_cd,
        "DEAL_YMD": deal_ymd,
        "numOfRows": "1000",
        "pageNo": "1",
    }
    resp = requests.get(API_URL, params=params, timeout=20)
    resp.raise_for_status()  # HTTP 오류면 여기서 예외

    root = ET.fromstring(resp.content)

    # API가 키 오류/한도초과 등을 XML 안에 담아 보내는 경우를 잡아준다
    result_code = root.findtext(".//resultCode")
    result_msg = root.findtext(".//resultMsg")
    if result_code not in (None, "00", "000"):
        raise RuntimeError(f"API 오류 [{result_code}] {result_msg}")

    rows = []
    for item in root.findall(".//item"):
        def g(tag):
            v = item.findtext(tag)
            return v.strip() if v else v
        rows.append({
            "단지명": g("aptNm"),
            "전용면적": g("excluUseAr"),
            "층": g("floor"),
            "거래금액(만원)": (g("dealAmount") or "").replace(",", ""),
            "계약년": g("dealYear"),
            "계약월": g("dealMonth"),
            "계약일": g("dealDay"),
            "법정동": g("umdNm"),
            "건축년도": g("buildYear"),
        })
    return rows


def main():
    if "여기에" in SERVICE_KEY:
        print("[!] 서비스키가 설정되지 않았습니다.")
        print("    환경변수 DATA_GO_KR_KEY 를 설정하거나 step0_fetch.py의 SERVICE_KEY에 키를 넣으세요.")
        print("    발급 방법은 SETUP_가이드.md 참고.")
        sys.exit(1)

    all_rows = []
    for gu_name, code in LAWD_CODES.items():
        for ymd in recent_months(MONTHS_BACK):
            try:
                rows = fetch_one(code, ymd)
                for r in rows:
                    r["구"] = gu_name
                all_rows.extend(rows)
                print(f"  {gu_name} {ymd}: {len(rows)}건")
            except Exception as e:
                print(f"  [실패] {gu_name} {ymd}: {e}")

    if not all_rows:
        print("가져온 데이터가 없습니다. 키/네트워크를 확인하세요.")
        return

    df = pd.DataFrame(all_rows)
    # 거래금액을 숫자로 바꿔서 정렬 (억 단위 보기 편하게)
    df["거래금액(만원)"] = pd.to_numeric(df["거래금액(만원)"], errors="coerce")
    df["거래금액(억)"] = (df["거래금액(만원)"] / 10000).round(2)

    print(f"\n총 {len(df)}건 수집 완료.\n")

    # 7~8억 구간만 뽑아서 미리보기 (우리 관심 예산대)
    target = df[(df["거래금액(억)"] >= 7) & (df["거래금액(억)"] <= 8)]
    print(f"── 7~8억 매매 거래: {len(target)}건 (상위 20건) ──")
    cols = ["구", "법정동", "단지명", "전용면적", "층", "거래금액(억)", "건축년도"]
    print(target.sort_values("거래금액(억)")[cols].head(20).to_string(index=False))

    # 전체 결과를 CSV로도 저장 (엑셀에서 열어볼 수 있음)
    out = "성남_매매실거래_원본.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n전체 데이터를 '{out}' 로 저장했습니다. (엑셀로 열어보세요)")


if __name__ == "__main__":
    main()
