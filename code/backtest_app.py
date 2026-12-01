"""Re-run the year-long backtest with the APP's analysis (seasonal rule + junk cleaner) vs the frozen method."""
import sys, json, pandas as pd
sys.path.insert(0, "../app")
from dealfinder import analysis as A
import analysis as F
d = json.load(open("../validation_histories.json")); TODAY = pd.Timestamp("2026-11-30")
res = {"frozen": [], "app": []}; nbad = 0
for pid, v in d.items():
    pts = [{"date": p["date"], "price": p["price"], "shopName": p["shop"]["name"]} for p in v["history"].get("points") or []]
    raw = F.to_daily(pts, end=TODAY, price_div=1.0); 
    if len(raw) < 400: continue
    cl, n = A.clean(raw); nbad += n
    for t in pd.date_range(max(raw.index[0] + pd.Timedelta(days=365), pd.Timestamp("2025-06-01")), TODAY - pd.Timedelta(days=30), freq="2D"):
        for name, s, fn in (("frozen", raw, F.assess), ("app", cl, A.assess)):
            p = raw[t]; fut = raw[t + pd.Timedelta(days=1): t + pd.Timedelta(days=30)]
            a = fn(s, t); res[name].append((pid, a.verdict in ("EXCEPTIONAL", "GOOD"), fut.min() < s[t] * 0.97))
print("junk days removed:", nbad)
for k, r in res.items():
    df = pd.DataFrame(r, columns=["pid", "flag", "beaten"]); f = df[df.flag]
    print(f"{k:7} flagged {len(f):5} days on {f.pid.nunique()} products | beaten within 30 d {f.beaten.mean():.1%} | base {df.beaten.mean():.1%}")
