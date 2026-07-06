"""룰엔진 계산이 설계문서 검증값과 맞는지 확인하는 간단한 테스트."""
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from loan_engine import Profile, summarize_purchase, summarize_jeonse, monthly_payment, 억, 만원


def eok(x):
    return f"{x/억:.2f}억"


print("=" * 60)
print("[매매] 7억, 무주택+생애최초, 소득 7천만 (기대: 약 3.5억, DSR 제약)")
p = Profile(cash=400_000_000, income=70_000_000, first_time=True, ownership="무주택")
s = summarize_purchase(p, 700_000_000)
for o in s["options"]:
    print(f"  {o['이름']:10} 가능={o['가능']!s:5} 한도={eok(o['한도']):>8}  {o['설명']}")
print(f"  → 최선: {s['best']['이름'] if s['best'] else '-'} {eok(s['best']['한도']) if s['best'] else ''}")
print(f"  → 취득세 {s['취득세']//만원}만원, 필요현금 {eok(s['필요현금(집값+취득세-대출)'])}")

print("=" * 60)
print("[매매] 7억, 무주택+생애최초, 소득 1억 (기대: 약 4.9억, LTV 제약)")
p = Profile(cash=400_000_000, income=100_000_000, first_time=True, ownership="무주택")
s = summarize_purchase(p, 700_000_000)
bank = next(o for o in s["options"] if o["이름"] == "은행 주담대")
print(f"  은행 주담대 한도 = {eok(bank['한도'])}  ({bank['설명']})")

print("=" * 60)
print("[매매] 7억, 무주택, 신생아특례 해당, 소득 1.2억 (기대: 4억 고정, DSR 미적용)")
p = Profile(cash=400_000_000, income=120_000_000, first_time=True, ownership="무주택",
            newborn=True, net_assets=300_000_000)
s = summarize_purchase(p, 700_000_000)
sn = next(o for o in s["options"] if o["이름"] == "신생아특례")
print(f"  신생아특례 가능={sn['가능']} 한도={eok(sn['한도'])} 월상환={sn['월상환액']//만원}만원 ({sn['금리']*100:.1f}%)")
print(f"  → 최선: {s['best']['이름']} {eok(s['best']['한도'])}")

print("=" * 60)
print("[매매] 5억, 무주택+생애최초, 소득 5천만 (기대: 디딤돌 가능)")
p = Profile(cash=200_000_000, income=50_000_000, first_time=True, ownership="무주택")
s = summarize_purchase(p, 500_000_000)
for o in s["options"]:
    print(f"  {o['이름']:10} 가능={o['가능']!s:5} 한도={eok(o['한도']):>8}")

print("=" * 60)
print("[전세] 8억, 무주택 (기대: SGI만 가능 최대 5억, 버팀목류 전부 불가)")
p = Profile(cash=350_000_000, income=70_000_000, ownership="무주택")
s = summarize_jeonse(p, 800_000_000)
for o in s["options"]:
    print(f"  {o['이름']:16} 가능={o['가능']!s:5} 한도={eok(o['한도']):>8}  {o['설명']}")
print(f"  → 최선: {s['best']['이름'] if s['best'] else '-'} {eok(s['best']['한도']) if s['best'] else ''}, 필요현금 {eok(s['필요현금(보증금-대출)'])}")

print("=" * 60)
print("[전세] 7억, 무주택 (기대: HUG/HF 4억, SGI 5억 모두 가능)")
p = Profile(cash=350_000_000, income=70_000_000, ownership="무주택")
s = summarize_jeonse(p, 700_000_000)
for o in s["options"]:
    print(f"  {o['이름']:16} 가능={o['가능']!s:5} 한도={eok(o['한도']):>8}")

print("=" * 60)
print("[월상환액 샘플] 3억, 연 4.2%, 30년")
print(f"  {monthly_payment(300_000_000, 0.042, 30)//만원:.0f}만원/월")
