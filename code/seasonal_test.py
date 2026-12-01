import json, pandas as pd, numpy as np
from analysis import *
d = json.load(open("../validation_histories.json"))
bt = pd.read_csv("../backtest_long_rows.csv", parse_dates=["t"]); bt["pid"] = bt.pid.astype(str)
S = {}
for pid, v in d.items():
    pts = [{"date": p["date"], "price": p["price"], "shopName": p["shop"]["name"]} for p in v["history"].get("points") or []]
    S[pid] = to_daily(pts, end=TODAY, price_div=1.0)
def ly_drop(s, t):
    """How much cheaper did it get in the 30 days after this date last year, vs its price on that date?"""
    a = t - pd.Timedelta(days=365)
    if a - pd.Timedelta(days=1) < s.index[0]: return None
    w = s[a: a + pd.Timedelta(days=30)]
    return float((w.iloc[0] - w.min()) / w.iloc[0])
bt["ly"] = [ly_drop(S[p], t) for p, t in zip(bt.pid, bt.t)]
pids = sorted(bt.pid.unique()); half = {p: ("explore" if i % 2 == 0 else "eval") for i, p in enumerate(pids)}
bt["grp"] = bt.pid.map(half)
for g in ["explore", "eval"]:
    f = bt[(bt.grp == g) & bt.proposed]
    print(f"\n{g}: proposed flagged {len(f)} days, beaten30 {f.beaten30.mean():.1%}")
    for th in ([0.05, 0.10, 0.15, 0.20] if g == "explore" else [0.10]):
        keep = f[~(f.ly >= th)]; drop = f[f.ly >= th]
        print(f"  rule ly_drop>={th:.0%}: removes {len(drop)} days (beaten30 {drop.beaten30.mean() if len(drop) else float('nan'):.0%})"
              f" -> kept {len(keep)}, beaten30 {keep.beaten30.mean():.1%}")
cal = bt[(bt.cat == "Julekalendere") & bt.proposed]
print("\nadvent calendars flagged", len(cal), "| removed by 10% rule", int((cal.ly >= 0.10).sum()))
