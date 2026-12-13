"""Which alert rule finds price drops worth jumping on, without crying wolf?
Data: 120 popular products, 12 categories, full multi-year Prisjakt history (validation_histories.json).
Replays every day: a rule sees only the past; the outcome looks 180 days ahead.

'Worth it' (hindsight): over the next 180 days the price never went more than 3% lower, and was at or
below today's price (+2%) on at most 10% of days. I.e. jumping on it beat waiting, and the chance was rare."""
import json, sys, itertools, numpy as np, pandas as pd
sys.path.insert(0, "../app")
from dealfinder import analysis as A
TODAY = pd.Timestamp("2026-11-30"); AHEAD = 180; COOL = 14

def series(v):
    pts = [{"date": p["date"], "price": p["price"], "shopName": p["shop"]["name"]} for p in v["history"].get("points") or []]
    return A.clean(A.to_daily(pts, end=TODAY, price_div=1.0))[0].dropna()

def day_rows(s, cat, pid, hist_cap=365, min_hist=90):
    v = s.values.astype(float); n = len(v); out = []
    start = max(min_hist, 1)
    for t in range(start, n - AHEAD):
        h = v[max(0, t - hist_cap):t]; p = v[t]
        if len(h) < min_hist: continue
        fut = v[t + 1:t + 1 + AHEAD]
        typ = np.median(h); low = h.min(); f10 = np.percentile(h, 10)
        out.append((pid, cat, t, p, 1 - p / typ, 1 - p / low, 1 - p / f10, (h <= p * 1.02).mean(),
                    fut.min() >= p * 0.97 and (fut <= p * 1.02).mean() <= 0.10,
                    1 - p / np.median(fut)))
    return out

COLS = ["pid", "cat", "t", "p", "drop", "vs_low", "vs_f10", "seen", "worth", "save_vs_wait"]

def build(hist_cap, min_hist):
    d = json.load(open("../validation_histories.json")); rows = []
    for pid, v in d.items():
        s = series(v)
        if len(s) < min_hist + AHEAD + 30: continue
        rows += day_rows(s, v["category"], pid, hist_cap, min_hist)
    return pd.DataFrame(rows, columns=COLS)

def alerts(df, mask):
    """Edge-triggered with the app's cooldown: alert when the rule turns true; then quiet for 14 days
    unless the price falls another 5%."""
    picked = []
    for pid, g in df.assign(m=mask).groupby("pid", sort=False):
        last_t, last_p, prev = -999, None, False
        for t, p, m in zip(g.t.values, g.p.values, g.m.values):
            if m and (not prev or (last_p and p <= last_p * 0.95)):
                if t - last_t >= COOL or (last_p and p <= last_p * 0.95):
                    picked.append((pid, t)); last_t, last_p = t, p
            prev = m
    return pd.MultiIndex.from_tuples(picked, names=["pid", "t"])

def score(df, mask, years):
    idx = alerts(df, mask)
    if len(idx) == 0: return dict(n=0, per_year=0, precision=np.nan, save=np.nan, recall=0)
    a = df.set_index(["pid", "t"]).loc[idx]
    # recall: rare great chances (worth it AND >=15% below usual) that got an alert within their episode
    g = df[df.worth & (df["drop"] >= 0.15)].copy()
    g["ep"] = (g.groupby("pid").t.diff() != 1).cumsum()
    hit = set(map(tuple, idx.to_frame().values))
    caught = g.groupby("ep").apply(lambda e: any((e.pid.iloc[0], t) in hit for t in e.t)).mean() if len(g) else np.nan
    return dict(n=len(a), per_year=len(a) / years, precision=a.worth.mean(), save=a.save_vs_wait.median(), recall=caught)

if __name__ == "__main__":
    for label, cap, mh in [("full history (up to 1 year looked back)", 365, 180), ("short history: 90 days, like a new product", 90, 90)]:
        df = build(cap, mh); years = df.groupby("pid").t.size().sum() / 365
        print(f"\n=== {label}: {df.pid.nunique()} products, {years:.0f} product-years; base rate worth-it days {df.worth.mean():.1%}")
        res = []
        for d, x, r in itertools.product([0, .10, .15, .20, .25, .30], [None, -.05, -.02, 0, .03, .05], [None, .01, .03, .05, .10]):
            m = df["drop"] >= d
            if x is not None: m &= df.vs_low >= x
            if r is not None: m &= df.seen <= r
            res.append(dict(drop=d, vs_low=x, seen=r, **score(df, m.values, years)))
        res = pd.DataFrame(res)
        # also: the app's current "truly good" proxy (10%+ below usual and rarely seen this cheap: verdict GOOD)
        res.to_csv(f"alerts_grid_{cap}.csv", index=False)
        ok = res[(res.n >= 15)]
        print("Best precision with at most 1 alert per product-year:")
        print(ok[ok.per_year <= 1.0].sort_values(["precision", "recall"], ascending=False).head(12).to_string(index=False))
        print("Reference rows:")
        for q in [(0.10, None, None), (0.15, None, None), (0.30, None, None), (0.50 if False else 0.30, 0, None)]:
            print(res[(res["drop"] == q[0]) & (res.vs_low.isna() if q[1] is None else res.vs_low == q[1]) & res.seen.isna()].to_string(index=False, header=False))
