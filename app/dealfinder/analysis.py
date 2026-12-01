"""Price-history analysis: turn a lowest-price series into an explainable buy assessment.

Input everywhere: a daily pandas Series (index = date, value = lowest market price in NOK),
forward-filled. Methods only ever look at data up to and including the evaluation day.
"""
from __future__ import annotations
import numpy as np, pandas as pd
from dataclasses import dataclass, field


# ---------------------------------------------------------------- data prep
EXCLUDE_SHOPS = set()   # the app passes the user's excluded-shop list

def to_daily(points, end=None, price_div=100.0, exclude_shops=EXCLUDE_SHOPS):
    """points: [{'date': iso, 'price': int, 'shopName': str}] change points -> daily forward-filled Series (NOK).
    Points set by excluded shops are dropped (the previous lowest price carries forward) - an approximation,
    since the true second-cheapest price on those days is unknown."""
    points = [p for p in points if p.get("shopName") not in (exclude_shops or ())]
    if not points: return pd.Series(dtype=float)
    end = pd.Timestamp.now(tz="Europe/Oslo").tz_localize(None).normalize() if end is None else end
    df = pd.DataFrame({"date": pd.to_datetime([p["date"] for p in points], utc=True)
                       .tz_convert("Europe/Oslo").tz_localize(None).normalize(),
                       "price": [p["price"] / price_div for p in points]})
    df = df.groupby("date")["price"].last()            # last change of the day wins
    idx = pd.date_range(df.index.min(), max(end, df.index.max()), freq="D")
    return df.reindex(idx).ffill()

# ---------------------------------------------------------------- helpers
def _theil_sen(y: np.ndarray):
    """Robust slope per day; ignores spikes. Returns (slope, intercept) with x = 0..n-1."""
    n = len(y); x = np.arange(n)
    if n < 10: return 0.0, float(np.median(y))
    i, j = np.triu_indices(n, 1)
    if len(i) > 20000:                                   # subsample for speed
        sel = np.random.default_rng(0).choice(len(i), 20000, replace=False); i, j = i[sel], j[sel]
    slope = float(np.median((y[j] - y[i]) / (j - i)))
    return slope, float(np.median(y - slope * x))

def _episodes(mask: np.ndarray):
    """Start/end index pairs of consecutive True runs."""
    runs, start = [], None
    for k, m in enumerate(mask):
        if m and start is None: start = k
        if not m and start is not None: runs.append((start, k - 1)); start = None
    if start is not None: runs.append((start, len(mask) - 1))
    return runs

def clean(s, ratio=0.4, keep_last=3):
    """Drop impossible prices (e.g. a mismatched accessory offer at 299 kr on 2,500 kr headphones): days far below
    the surrounding 2-month median. The last few days are never touched, so a real price crash today still shows."""
    if len(s) < 30: return s, 0
    med = s.rolling(61, center=True, min_periods=15).median()
    bad = (s < med * ratio).fillna(False)
    bad.iloc[-keep_last:] = False
    return s.mask(bad).ffill(), int(bad.sum())

def _kr(v): return f"{v:,.0f}".replace(",", " ") + " kr"

def last_year_drop(s, t):
    """How much cheaper the product got in the 30 days after this date last year, vs its price on that date."""
    a = t - pd.Timedelta(days=365)
    if a - pd.Timedelta(days=1) < s.index[0]: return None
    w = s[a: a + pd.Timedelta(days=30)].dropna()
    if w.empty: return None
    return float((w.iloc[0] - w.min()) / w.iloc[0])

# ---------------------------------------------------------------- baseline methods
def m_store_banner(s, t):
    """What a shop banner implies: discount vs highest price of the previous 30 days."""
    past = s[:t].iloc[-31:-1]
    if past.empty: return None
    ref = past.max(); return (ref - s[t]) / ref

def m_omnibus(s, t):
    """EU-style 'prior price': discount vs lowest price of the previous 30 days."""
    past = s[:t].iloc[-31:-1]
    if past.empty: return None
    ref = past.min(); return (ref - s[t]) / ref

def m_prisjakt_like(s, t, window=90):
    """Prisjakt's published approach: OLS trend over 90 days, deal if >=5% below expected."""
    past = s[:t].iloc[-window - 1:-1]
    if len(past) < 20: return None
    x = np.arange(len(past)); a, b = np.polyfit(x, past.values, 1)
    expected = a * len(past) + b
    return (expected - s[t]) / expected

# ---------------------------------------------------------------- proposed method
@dataclass
class Assessment:
    price: float
    verdict: str                      # EXCEPTIONAL / GOOD / FAIR-SALE / NORMAL / ABOVE-NORMAL / INSUFFICIENT
    score: float                      # 0-100, higher = better time to buy
    confidence: str                   # low / medium / high
    metrics: dict = field(default_factory=dict)
    reasons: list = field(default_factory=list)

def assess(s: pd.Series, t=None, window=365, jitter=0.02) -> Assessment:
    """Assess price on day t using up to `window` days of prior history.

    Key ideas
    - Compare with what the product has *actually been available for*, time-weighted:
      the percentile of days that were at least as cheap as today.
    - 'Typical price' = time-weighted median; 'sale floor' = 10th percentile (robust low:
      a 1-day clearance blip cannot move it unless it repeats).
    - Recurrence: how many separate episodes reached today's price (within jitter), and when the last
      one ended. Frequent recurrence => 'it will come around again'.
    - Lifecycle drift: Theil-Sen slope over the window. If prices fall steadily, compare today against
      the trend line, not the stale median.
    - Prices within `jitter` (2%) are treated as equal: marketplace sellers oscillate by a few kroner.
    """
    t = s.index[-1] if t is None else pd.Timestamp(t)
    hist_all = s[:t].iloc[-window - 1:-1].dropna()
    p = float(s[t])
    # Days the price has already sat at today's level (the ongoing sale). They are excluded from the
    # comparison base: otherwise a 10-day Black Friday makes itself look 'common'.
    va = hist_all.values; run = 0
    while run < len(va) and va[-1 - run] <= p * (1 + jitter): run += 1
    hist = hist_all.iloc[:len(va) - run]
    n = len(hist)
    if run >= 45:
        return Assessment(p, "NORMAL", 40, "medium" if run >= 90 else "low",
                          {"days": len(va), "current_run_days": run},
                          [f"Price has held at this level for {run} days: this is the regular price now, "
                           "not a temporary sale"])
    if n < 14:
        return Assessment(p, "INSUFFICIENT", 50, "low", {"days": n, "current_run_days": run},
                          [f"Only {n} days of history before the current price"])

    v = hist.values
    typical = float(np.median(v))
    floor10 = float(np.percentile(v, 10))
    low = float(v.min())
    pct_cheaper_days = float((v <= p * (1 + jitter)).mean())      # share of days at or below today's price
    # recurrence of today's price level
    eps = _episodes(v <= p * (1 + jitter))
    n_eps = len(eps)
    days_since = (n - 1 - eps[-1][1]) if eps else None
    # lifecycle drift
    slope, icpt = _theil_sen(v)
    trend_today = icpt + slope * n
    drift_90 = slope * 90 / typical                               # relative change per 90 days
    ref = trend_today if abs(drift_90) > 0.04 else typical        # use trend only when meaningful
    vs_ref = (ref - p) / ref
    vs_floor = (floor10 - p) / floor10
    # how long was the all-time low held? (detect unrepresentative blips)
    low_days = int((v <= low * (1 + jitter)).sum())

    # ---- score: mostly "how rarely has it been this cheap", plus depth vs typical
    rarity = 1 - pct_cheaper_days                                 # 1.0 = never this cheap before
    score = float(100 * (0.6 * rarity + 0.4 * np.clip((vs_ref + 0.05) / 0.30, 0, 1)))

    reasons = []
    if pct_cheaper_days == 0:
        reasons.append(f"Cheapest in the {n} days before this sale")
    else:
        reasons.append(f"At or below this price on {pct_cheaper_days:.0%} of the {n} days before this sale")
    if run:
        reasons.append(f"Current price has held for {run} day(s)")
    reasons.append(f"Typical price {_kr(typical)}; today is {abs(vs_ref):.0%} {'under' if vs_ref >= 0 else 'over'} the "
                   f"{'trend-adjusted ' if ref is trend_today else ''}typical price")
    if abs(drift_90) > 0.04:
        reasons.append(f"Price drifting {drift_90:+.0%} per 90 days (lifecycle), judged against trend")
    if n_eps and pct_cheaper_days > 0:
        reasons.append(f"Reached this level {n_eps}x before; last time {days_since} days ago")
    if low < floor10 * 0.93 and low < p * 0.97 and low_days <= 3:
        reasons.append(f"Record low {_kr(low)} lasted only {low_days} day(s), treated as an outlier")

    # ---- verdict
    if n < 180 and rarity == 1:
        reasons.append(f"History covers only {n} days, so a yearly sale (e.g. last Black Friday) is invisible")
    if p <= low * (1 - jitter) and vs_ref >= 0.08:      verdict = "EXCEPTIONAL"
    elif rarity >= 0.93 and vs_ref >= 0.07:             verdict = "GOOD"
    elif vs_ref >= 0.05:                                 verdict = "FAIR-SALE"       # discounted, but a recurring level
    elif vs_ref >= -0.03:                                verdict = "NORMAL"
    else:                                                verdict = "ABOVE-NORMAL"
    # Seasonal check: did it get much cheaper in the month after this date last year? (validated: removes
    # most false deals on seasonal goods such as advent calendars; held-out beaten-within-30-days 23.2% -> 21.9%)
    ly = last_year_drop(s, t)
    if ly is not None and ly >= 0.10:
        reasons.append(f"Last year it fell another {ly:.0%} in the month after this date: likely seasonal")
        if verdict in ("EXCEPTIONAL", "GOOD"): verdict = "FAIR-SALE"
    # With under 6 months of history, "lowest ever" is not meaningful (validated: EXCEPTIONAL on 3-month history was
    # beaten within 30 days 18% of the time vs 11.5% on full history), so the top label needs a longer record.
    if verdict == "EXCEPTIONAL" and n < 180:
        verdict = "GOOD"; reasons.append("Rated 'good' rather than 'exceptional' until there are 6 months of history")
    if verdict == "FAIR-SALE" and n_eps >= 3 and days_since is not None and days_since <= 60:
        reasons.append("Recurring sale level: likely to come around again")

    conf = "high" if n >= 300 else "medium" if n >= 150 else "low"   # a full year is needed to see seasonal sales
    m = dict(days=n, current_run_days=run, typical=typical, floor10=floor10, low=low, low_days=low_days,
             pct_cheaper_days=pct_cheaper_days, episodes=n_eps, days_since=days_since,
             drift_90=drift_90, vs_ref=vs_ref, vs_floor=vs_floor, last_year_drop=ly, ref=ref)
    return Assessment(p, verdict, round(score, 1), conf, m, reasons)

# ---------------------------------------------------------------- buy now or wait?
# Validated 2026-12-01 on 85 products with full history, fitted on half and tested on the other half
# (research/buywait.py, simulate2.py). Findings that shape this:
# - "Wait for a sale" in general does NOT save money on average: prices often drift up while waiting.
# - Saying WAIT only when the price is >3% above usual on a product that goes on sale >=3x a year, or when
#   the model gives >45% and the price is above its typical sale price, saved ~6-7% on average when it fired
#   (median 5-6%, ~6 weeks), on unseen products.
# - The exact date of the next sale cannot be predicted from the gap between past sales; how OFTEN a product
#   goes on sale does predict the chance of a sale within 30 days (5% to 61%).
import json as _json, os as _os
_BW = _json.load(open(_os.path.join(_os.path.dirname(__file__), "buywait_model.json")))
SALE_DEPTH = 0.07

def _sale_stats(hist, ref):
    mask = hist.values <= ref * (1 - SALE_DEPTH); merged = []
    for s0, e0 in _episodes(mask):
        if merged and s0 - merged[-1][1] <= 4: merged[-1] = (merged[-1][0], e0)
        else: merged.append((s0, e0))
    n = len(hist); starts = [a for a, _ in merged]; gaps = np.diff(starts) if len(starts) > 1 else []
    troughs = [float(hist.values[a:b + 1].min()) for a, b in merged]
    return dict(n_sales=len(merged), median_gap=float(np.median(gaps)) if len(gaps) else None,
                since_start=(n - 1 - starts[-1]) if starts else None,
                sale_price=float(np.median(troughs)) if troughs else None, on_sale=bool(mask[-1]) if n else False)

def buy_or_wait(s, a=None, t=None):
    """Advice for buying today: BUY (rare price), WAIT (inflated, likely cheaper soon) or OK (fine either way)."""
    t = s.index[-1] if t is None else pd.Timestamp(t)
    a = a or assess(s, t); m = a.metrics
    hist = s[:t].iloc[-366:-1].dropna(); p = float(s[t])
    if len(hist) < 30: return None
    typ = float(np.median(hist.values)); ss = _sale_stats(hist, typ)
    sale_price = ss["sale_price"] or float(np.percentile(hist.values, 10))
    spy = ss["n_sales"] * 365 / len(hist)
    pcd = m.get("pct_cheaper_days")
    f = dict(vs_typ=(typ - p) / typ, vs_sale=(sale_price - p) / sale_price,
             rarity=1 - (pcd if pcd is not None else float((hist.values <= p * 1.02).mean())), sales_per_year=spy,
             due=min(3.0, ss["since_start"] / ss["median_gap"]) if ss["median_gap"] and ss["since_start"] is not None else 1.0,
             drift=m.get("drift_90") or 0.0, ly=last_year_drop(s, t) or 0.0,
             run=min(m.get("current_run_days", 0) or 0, 60) / 60, short_hist=float(len(hist) < 180))
    x = (np.array([f[k] for k in _BW["features"]]) - np.array(_BW["mu"])) / np.array(_BW["sd"])
    p30 = float(1 / (1 + np.exp(-(_BW["w"][0] + x @ np.array(_BW["w"][1:])))))
    k = int(np.searchsorted(_BW["sale_chance_edges"], spy, side="right") - 1)
    sale30 = None if ss["on_sale"] else float(_BW["sale_chance"][max(0, k)])
    if (f["vs_typ"] < -0.03 and spy >= 3) or (p30 > 0.45 and f["vs_sale"] < -0.02): advice = "WAIT"
    elif a.verdict in ("GOOD", "EXCEPTIONAL"): advice = "BUY"
    else: advice = "OK"
    return dict(advice=advice, p_cheaper30=round(p30, 2), sale_chance30=sale30, sales_per_year=round(spy, 1),
                sale_price=round(sale_price), vs_sale=round(f["vs_sale"], 3), on_sale=ss["on_sale"],
                history_days=len(hist), seasonal=round(f["ly"], 2))
