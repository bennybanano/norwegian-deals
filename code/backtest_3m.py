"""How good is the verdict when only 3 months of history are available (free mode) vs full history?"""
import sys, json, pandas as pd
sys.path.insert(0, "../app")
from dealfinder import analysis as A
import analysis as F
d = json.load(open("../validation_histories.json")); TODAY = pd.Timestamp("2026-11-30")
res = {"full": [], "3m": [], "3m_capped": []}
for pid, v in d.items():
    pts = [{"date": p["date"], "price": p["price"], "shopName": p["shop"]["name"]} for p in v["history"].get("points") or []]
    raw = F.to_daily(pts, end=TODAY, price_div=1.0)
    if len(raw) < 400: continue
    cl, _ = A.clean(raw)
    for t in pd.date_range(max(raw.index[0] + pd.Timedelta(days=365), pd.Timestamp("2025-06-01")), TODAY - pd.Timedelta(days=30), freq="2D"):
        fut = raw[t + pd.Timedelta(days=1): t + pd.Timedelta(days=30)]; beaten = fut.min() < cl[t] * 0.97
        full = A.assess(cl, t).verdict; short = A.assess(cl[t - pd.Timedelta(days=90):], t).verdict
        res["full"].append((pid, full in ("EXCEPTIONAL", "GOOD"), full == "EXCEPTIONAL", beaten))
        res["3m"].append((pid, short in ("EXCEPTIONAL", "GOOD"), short == "EXCEPTIONAL", beaten))
for k in ("full", "3m"):
    df = pd.DataFrame(res[k], columns=["pid", "flag", "exc", "beaten"]); f = df[df.flag]; e = df[df.exc]
    print(f"{k:5} flagged {len(f):5} days | beaten within 30 d {f.beaten.mean():.1%} | of which EXCEPTIONAL {len(e)} beaten {e.beaten.mean():.1%} | base {df.beaten.mean():.1%}")
