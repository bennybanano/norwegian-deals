import pandas as pd, numpy as np, warnings; warnings.filterwarnings("ignore")
from alerts_study import build, score
df = build(365, 180); years = df.groupby("pid").t.size().sum() / 365
# 1) volume/precision frontier over drop x seen (the two levers that mattered)
res = []
for d in [.10,.12,.15,.18,.20,.22,.25,.28,.30,.35]:
    for r in [None,.01,.02,.03,.05,.08,.10,.15]:
        m = (df["drop"] >= d) & ((df.seen <= r) if r is not None else True)
        res.append(dict(drop=d, seen=r, **score(df, m.values, years)))
res = pd.DataFrame(res); res.to_csv("alerts_frontier.csv", index=False)
for lo, hi in [(0.15,0.4),(0.4,0.8),(0.8,1.3),(1.3,2.2)]:
    b = res[(res.per_year > lo) & (res.per_year <= hi)].sort_values("precision", ascending=False).head(3)
    print(f"--- {lo}-{hi} alerts/product-year"); print(b.to_string(index=False))
# 2) halves: stability of the chosen rules
pids = sorted(df.pid.unique()); half = {p: i % 2 for i, p in enumerate(pids)}
for name, d, r in [("current-ish: 10% + seen<=10%", .10, .10), ("fewer", .30, .03), ("balanced", .25, .05), ("more", .20, .05), ("plain 25% drop", .25, None)]:
    out = []
    for h in (0, 1):
        sub = df[df.pid.map(half) == h]; y = sub.groupby("pid").t.size().sum() / 365
        m = (sub["drop"] >= d) & ((sub.seen <= r) if r is not None else True)
        s = score(sub, m.values, y); out.append(f"{s['per_year']:.2f}/yr prec {s['precision']:.0%} save {s['save']:.0%} recall {s['recall']:.0%}")
    print(f"{name:32s} half A: {out[0]} | half B: {out[1]}")
# 3) routine-deep-sale categories: what a plain % rule does vs drop+rarity
for cat, g in df.groupby("cat"):
    y = g.groupby("pid").t.size().sum() / 365
    a = score(g, ((g["drop"] >= .30)).values, y); b = score(g, ((g["drop"] >= .25) & (g.seen <= .05)).values, y)
    deep = (g["drop"] >= .30).mean()
    print(f"{cat:28s} days >=30% off: {deep:5.1%} | plain 30%: {a['per_year']:.2f}/yr prec {a['precision']:.0%} | 25%+rare: {b['per_year']:.2f}/yr prec {b['precision']:.0%}")
