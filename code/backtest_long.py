"""Year-long out-of-sample backtest of the frozen method on ReefAPI full histories (120 popular products, 12 categories)."""
import json, numpy as np, pandas as pd, sys
from analysis import *
SKIP_MEMBER = "--no-member" in sys.argv
d = json.load(open("../validation_histories.json"))
def series(v):
    pts = [{"date": p["date"], "price": p["price"], "shopName": p["shop"]["name"]} for p in v["history"].get("points") or []
           if not (SKIP_MEMBER and p.get("member_price"))]
    return to_daily(pts, end=TODAY, price_div=1.0)
rows = []
for pid, v in d.items():
    s = series(v)
    if len(s) < 400: continue
    start = max(s.index[0] + pd.Timedelta(days=365), pd.Timestamp("2025-06-01"))
    for t in pd.date_range(start, TODAY - pd.Timedelta(days=30), freq="2D"):
        p = s[t]; f30 = s[t + pd.Timedelta(days=1): t + pd.Timedelta(days=30)]
        f90 = s[t + pd.Timedelta(days=1): t + pd.Timedelta(days=90)]
        a = assess(s, t)
        rows.append(dict(pid=pid, cat=v["category"], t=t, price=p, beaten30=f30.min() < p * 0.97,
            full90=t + pd.Timedelta(days=90) <= TODAY, beaten90=f90.min() < p * 0.97, regret90=(p - f90.min()) / p,
            banner=(m_store_banner(s, t) or 0) >= 0.10, omnibus=(m_omnibus(s, t) or 0) >= 0.05,
            pjlike=(m_prisjakt_like(s, t) or 0) >= 0.05, proposed=a.verdict in ("EXCEPTIONAL", "GOOD"),
            fair=a.verdict == "FAIR-SALE", verdict=a.verdict, bf=t.month == 11 and 20 <= t.day <= 30 and t.year == 2025))
bt = pd.DataFrame(rows); bt.to_csv("../backtest_long_rows.csv", index=False)
print(f"{bt.pid.nunique()} products, {len(bt)} product-days (every 2nd day, Jun 2025 to Oct 2026)"
      + (" | member-only prices excluded" if SKIP_MEMBER else ""))
print(f"base rate: beaten >3% within 30 d {bt.beaten30.mean():.0%}; within 90 d {bt[bt.full90].beaten90.mean():.0%}")
print(f"{'method':10} {'days':>6} {'prods':>5} {'beaten30':>9} {'beaten90':>9} {'med regret90':>12}")
for m in ["banner", "omnibus", "pjlike", "proposed", "fair"]:
    f = bt[bt[m]]; f9 = f[f.full90]
    print(f"{m:10} {len(f):6} {f.pid.nunique():5} {f.beaten30.mean():9.0%} {f9.beaten90.mean():9.0%} {f9.regret90.median():12.1%}")
print("\nBlack Friday 2025 window (20-30 Nov 2025):")
b = bt[bt.bf]
for m in ["banner", "omnibus", "pjlike", "proposed"]:
    f = b[b[m]]; print(f"  {m:10} flagged {len(f):4} days | beaten within 90 d: {f.beaten90.mean():.0%}")
print("  verdict mix:", b.verdict.value_counts().to_dict())
print("\nBy category, proposed method:")
for c, g in bt.groupby("cat"):
    f = g[g.proposed]; print(f"  {c:28} flagged {len(f):4} | beaten30 {f.beaten30.mean() if len(f) else float('nan'):.0%} | base {g.beaten30.mean():.0%}")
