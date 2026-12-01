import json, numpy as np, pandas as pd
from analysis import *

def show(name, s, t=None):
    a = assess(s, t)
    t = s.index[-1] if t is None else pd.Timestamp(t)
    b, o, pj = m_store_banner(s, t), m_omnibus(s, t), m_prisjakt_like(s, t)
    f = lambda x: "  n/a" if x is None else f"{x:+5.0%}"
    print(f"\n### {name}\n  price {a.price:,.0f} kr | verdict {a.verdict} | score {a.score} | confidence {a.confidence}")
    print(f"  baselines: shop-banner {f(b)} | vs-30d-low {f(o)} | prisjakt-like {f(pj)}")
    for r in a.reasons: print("   -", r)
    return a

# =========================================================== A. SYNTHETIC (logic checks only)
print("=" * 70, "\nA. SYNTHETIC SCENARIOS (constructed, not real data)\n" + "=" * 70)
idx = pd.date_range(end=TODAY, periods=730, freq="D")
def series(f): return pd.Series([f(i) for i in range(730)], index=idx, dtype=float)

# A1: user's example - inflated regular 6000, recurring sales at 3000, now 4000
s1 = series(lambda i: 3000 if (i % 180) in range(120, 141) else 6000); s1.iloc[-5:] = 4000
show("A1 Recurring-sale product: 6000 regular, 3-week sales at 3000 twice a year, now 4000", s1)
# A2: stable 6000 for 2 years, now 4000
s2 = series(lambda i: 6000); s2.iloc[-3:] = 4000
show("A2 Stable 6000 for 2 years, now 4000", s2)
# A3: depreciation 8000 -> ~5000, with 10% sales every ~2 months; today at trend vs below trend
base = lambda i: 8000 - 4.1 * i
s3 = series(lambda i: base(i) * (0.9 if i % 60 < 7 else 1.0))
show("A3a Depreciating product, today on trend line", s3)
s3b = s3.copy(); s3b.iloc[-2:] = base(729) * 0.85
show("A3b Depreciating product, today 15% below trend", s3b)
# A4: one-day pricing error at 2500 in an otherwise stable 5000 product, now 4300
s4 = series(lambda i: 5000); s4.iloc[300] = 2500; s4.iloc[-2:] = 4300
show("A4 Stable 5000 with a one-day 2500 pricing error, now 4300", s4)
# A5: price hiked 6500 for 3 weeks before Black Friday, 'sale' back to 5000
s5 = series(lambda i: 5000); s5.iloc[-25:-4] = 6500; s5.iloc[-4:] = 5000
show("A5 Hiked to 6500 three weeks before 'sale' back to normal 5000", s5)

# =========================================================== B/C. REAL PRISJAKT DATA
data = json.load(open("../data_prisjakt_3m.json"))
series_by = {pid: (d["group"], d["name"].replace("&quot;", '"'), to_daily(d["history"])) for pid, d in data.items()}
for grp, title in [("explore", "B. REAL - EXPLORATORY SET (used to develop the method)"),
                   ("eval", "C. REAL - EVALUATION SET (held out, assessed once)")]:
    print("\n" + "=" * 70 + f"\n{title}\n  Data: prisjakt.no lowest market price, ~90 days to {TODAY.date()}\n" + "=" * 70)
    for pid, (g, name, s) in series_by.items():
        if g == grp and len(s) > 20: show(f"{name} [{pid}]", s)

# =========================================================== D. BACKTEST
# For each product and each day t (from day 30, leaving >=14 days of future), record whether each
# method flags a deal, and whether that price was beaten by >3% within the next 30 days.
rows = []
for pid, (g, name, s) in series_by.items():
    if len(s) < 60: continue
    for k in range(30, len(s) - 14):
        t = s.index[k]; p = s.iloc[k]
        fut = s.iloc[k + 1:k + 31]
        beaten = (fut.min() < p * 0.97)
        a = assess(s, t)
        rows.append(dict(pid=pid, group=g, t=t, beaten=beaten,
            banner=(m_store_banner(s, t) or 0) >= 0.10,
            omnibus=(m_omnibus(s, t) or 0) >= 0.05,
            pjlike=(m_prisjakt_like(s, t) or 0) >= 0.05,
            proposed=a.verdict in ("EXCEPTIONAL", "GOOD")))
bt = pd.DataFrame(rows)
print("\n" + "=" * 70 + "\nD. BACKTEST: of the days each method flagged as a deal, how often was the price\n"
      "   beaten by >3% within the following 30 days? (lower = better advice)\n" + "=" * 70)
for grp in ["explore", "eval"]:
    sub = bt[bt.group == grp]
    print(f"\n  {grp}: {sub.pid.nunique()} products, {len(sub)} product-days, base rate beaten = {sub.beaten.mean():.0%}")
    for m in ["banner", "omnibus", "pjlike", "proposed"]:
        f = sub[sub[m]]
        print(f"   {m:9} flagged {len(f):4} days on {f.pid.nunique():2} products | beaten afterwards: "
              f"{(f.beaten.mean() if len(f) else float('nan')):.0%}")
bt.to_csv("../backtest_rows.csv", index=False)
