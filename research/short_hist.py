"""Does the WAIT advice still save money when only 90 days of history exist (the free mode at first)?"""
import json, sys, numpy as np, pandas as pd
sys.path.insert(0, "../app")
from dealfinder import analysis as A
TODAY = pd.Timestamp("2026-11-30"); d = json.load(open("../validation_histories.json"))
out = {90: [], 365: []}
for i, (pid, v) in enumerate(sorted(d.items())):
    if i % 2 == 0: continue                                    # test half only
    pts = [{"date": p["date"], "price": p["price"], "shopName": p["shop"]["name"]} for p in v["history"]["points"]]
    s = A.clean(A.to_daily(pts, end=TODAY, price_div=1.0))[0]
    if len(s) < 400: continue
    for t in pd.date_range(s.index[0] + pd.Timedelta(days=200), TODAY - pd.Timedelta(days=90), freq="6D"):
        p = s[t]; fut = s[t + pd.Timedelta(days=1): t + pd.Timedelta(days=60)]
        for win in (90, 365):
            ss = s[t - pd.Timedelta(days=win):]
            b = A.buy_or_wait(ss[:t], t=t)
            if not b: continue
            # price paid if following WAIT: first later day at/below the usual price, else day 60
            typ = float(np.median(ss[:t].iloc[-366:-1].values))
            later = fut[fut <= typ]; paid = later.iloc[0] if len(later) else fut.iloc[-1]
            out[win].append((b["advice"], (p - paid) / p, (p - fut.min()) / p))
for win, r in out.items():
    df = pd.DataFrame(r, columns=["advice", "save_if_wait", "best_possible"])
    g = df.groupby("advice").agg(share=("advice", "size"), save_if_wait=("save_if_wait", "mean"), median=("save_if_wait", "median"))
    g["share"] = g["share"] / len(df)
    print(f"\nHistory window {win} days (test half):\n", g.round(3).to_string())
