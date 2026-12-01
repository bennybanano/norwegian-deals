"""Research: 'real discount', buy-now-or-wait probability, and next-sale timing from price history.
Data: 120 popular products with full multi-year Prisjakt history (ReefAPI, fetched 2026-12-01).
Everything at day t uses only data up to t. Products are split in two halves: fit on one, test on the other."""
import json, sys, numpy as np, pandas as pd
sys.path.insert(0, "../app")
from dealfinder import analysis as A
TODAY = pd.Timestamp("2026-11-30"); SALE = 0.07; rng = np.random.default_rng(0)

def series(v):
    pts = [{"date": p["date"], "price": p["price"], "shopName": p["shop"]["name"]} for p in v["history"].get("points") or []]
    return A.clean(A.to_daily(pts, end=TODAY, price_div=1.0))[0]

def sale_stats(hist, ref):
    """Sale episodes in past history (price <= ref*(1-SALE)), merging gaps <= 3 days."""
    mask = (hist.values <= ref * (1 - SALE))
    eps = A._episodes(mask); merged = []
    for s, e in eps:
        if merged and s - merged[-1][1] <= 4: merged[-1] = (merged[-1][0], e)
        else: merged.append((s, e))
    n = len(hist); starts = [s for s, _ in merged]
    gaps = np.diff(starts) if len(starts) > 1 else []
    troughs = [float(hist.values[s:e + 1].min()) for s, e in merged]
    return dict(n_sales=len(merged), median_gap=float(np.median(gaps)) if len(gaps) else None,
                since_start=(n - 1 - starts[-1]) if starts else None, since_end=(n - 1 - merged[-1][1]) if merged else None,
                sale_price=float(np.median(troughs)) if troughs else None, on_sale=bool(mask[-1]) if n else False)

def features(s, t):
    a = A.assess(s, t); m = a.metrics
    hist = s[:t].iloc[-366:-1].dropna(); p = float(s[t])
    if len(hist) < 90: return None
    typ = float(np.median(hist.values)); ss = sale_stats(hist, typ)
    sale_price = ss["sale_price"] or float(np.percentile(hist.values, 10))
    run = m.get("current_run_days", 0) or 0
    f = dict(
        vs_typ=(typ - p) / typ,                         # real discount vs usual price
        vs_sale=(sale_price - p) / sale_price,          # vs its typical sale price (negative = above it)
        rarity=1 - (m.get("pct_cheaper_days") if m.get("pct_cheaper_days") is not None else (hist.values <= p * 1.02).mean()),
        sales_per_year=ss["n_sales"] * 365 / len(hist),
        due=min(3.0, (ss["since_start"] / ss["median_gap"])) if ss["median_gap"] and ss["since_start"] is not None else 1.0,
        drift=m.get("drift_90") or 0.0,
        ly=(A.last_year_drop(s, t) or 0.0),
        run=min(run, 60) / 60, short_hist=float(len(hist) < 180))
    ss["sale_price"] = sale_price
    return f, dict(price=p, typ=typ, verdict=a.verdict, **ss)

d = json.load(open("../validation_histories.json")); rows = []
for i, (pid, v) in enumerate(sorted(d.items())):
    s = series(v)
    if len(s) < 400: continue
    for t in pd.date_range(s.index[0] + pd.Timedelta(days=200), TODAY - pd.Timedelta(days=90), freq="3D"):
        r = features(s, t)
        if not r: continue
        f, info = r; p = info["price"]
        fut = s[t + pd.Timedelta(days=1): t + pd.Timedelta(days=90)]
        # next sale start (relative to today's usual price), if not on sale now
        nxt = None
        if not info["on_sale"]:
            hit = np.where(fut.values <= info["typ"] * (1 - SALE))[0]
            nxt = int(hit[0]) + 1 if len(hit) else None
        rows.append(dict(pid=pid, cat=v["category"], half=i % 2, t=t, **f, **{k: info[k] for k in ("price", "typ", "sale_price", "verdict", "median_gap", "since_start", "on_sale")},
                         beaten30=fut[:30].min() < p * 0.97, beaten60=fut[:60].min() < p * 0.97,
                         save60=(p - fut[:60].min()) / p, next_sale=nxt))
df = pd.DataFrame(rows); df.to_pickle("buywait_rows.pkl")
print(f"{df.pid.nunique()} products, {len(df)} product-days; train half {int((df.half==0).sum())}, test half {int((df.half==1).sum())}")
