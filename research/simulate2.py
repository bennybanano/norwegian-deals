"""Asymmetric advice: buy by default, say WAIT only on strong evidence. Plus next-sale timing accuracy. TEST half."""
import json, numpy as np, pandas as pd
from model import predict, F
df = pd.read_pickle("buywait_rows.pkl"); M = json.load(open("buywait_model.json"))
df["p30"] = predict(M["beaten30"], df[F].values.astype(float))
def run(sub, wait_now, buy_later, max_wait=60):
    """At t0: if not wait_now -> buy. Otherwise buy at first later day where buy_later, or at max_wait."""
    res = []
    for pid, g in sub.groupby("pid"):
        g = g.sort_values("t").reset_index(drop=True); T = g.t.values; P = g.price.values
        for i in range(len(g)):
            if T[i] + np.timedelta64(max_wait, "D") > T[-1]: break
            r0 = g.iloc[i]
            if not wait_now(r0): res.append((0.0, 0.0, False, False)); continue
            j = i + 1
            while T[j] < T[i] + np.timedelta64(max_wait, "D") and not buy_later(g.iloc[j]): j += 1
            res.append(((P[i] - P[j]) / P[i], (T[j] - T[i]) / np.timedelta64(1, "D"), P[j] > P[i] * 1.005, True))
    r = np.array(res, dtype=float); w = r[r[:, 3] == 1]
    return dict(share_wait=r[:, 3].mean(), saved_all=r[:, 0].mean(), saved_when_wait=w[:, 0].mean() if len(w) else 0,
                med_when_wait=np.median(w[:, 0]) if len(w) else 0, days=w[:, 1].mean() if len(w) else 0, worse=w[:, 2].mean() if len(w) else 0)
for half, name in ((0, "train"), (1, "TEST (unseen)")):
    sub = df[df.half == half]; print(f"\n== {name}: {sub.pid.nunique()} products")
    rules = {
        "wait if 'Above normal', buy once back at/below usual": (lambda r: r.verdict == "ABOVE-NORMAL", lambda r: r.vs_typ >= 0),
        "wait if >3% above usual, buy once at/below usual": (lambda r: r.vs_typ < -0.03, lambda r: r.vs_typ >= 0),
        "wait if >3% above usual AND >=3 sales/yr, buy at/below usual": (lambda r: r.vs_typ < -0.03 and r.sales_per_year >= 3, lambda r: r.vs_typ >= 0),
        "wait if chance cheaper >50%, buy when <35%": (lambda r: r.p30 > 0.5, lambda r: r.p30 < 0.35),
        "wait if chance >45% AND above typical sale price, buy at sale price": (lambda r: r.p30 > 0.45 and r.vs_sale < -0.02, lambda r: r.vs_sale >= -0.01),
    }
    for k, (a, b) in rules.items():
        x = run(sub, a, b)
        print(f"  {k:66} says wait {x['share_wait']:4.0%} of days | when it says wait: saves {x['saved_when_wait']:5.1%} avg"
              f" (median {x['med_when_wait']:4.1%}), waits {x['days']:4.1f} d, pays more {x['worse']:3.0%} | overall {x['saved_all']:+.2%}")
# ---- next-sale timing: predicted from typical gap between sales vs actual (test half, not on sale today)
te = df[(df.half == 1) & (~df.on_sale)].copy()
te["pred"] = np.where(te.median_gap.notna() & te.since_start.notna(), np.clip(te.median_gap - te.since_start, 3, 90), np.nan)
ok = te[te.pred.notna()]; act = ok.next_sale.fillna(91)
print(f"\nNext sale (>=7% under usual) on test half, {len(ok)} days with a sale history:")
print(f"  actually started within 30 days: {(act<=30).mean():.0%}; within 90: {(act<=90).mean():.0%}")
for lo, hi, lab in ((0, 30, "predicted within 30 d"), (30, 60, "predicted 30-60 d"), (60, 91, "predicted 60-90 d")):
    s = ok[(ok.pred >= lo) & (ok.pred < hi)]; a = s.next_sale.fillna(91)
    print(f"  {lab:22} n={len(s):5} | actually within 30 d {(a<=30).mean():4.0%}, 30-60 d {((a>30)&(a<=60)).mean():4.0%}, 60-90 d {((a>60)&(a<=90)).mean():4.0%}, none in 90 d {(a>90).mean():4.0%}")
spy = te.groupby(pd.cut(te.sales_per_year, [-.01, .5, 2, 4, 8, 99]), observed=True).next_sale.apply(lambda x: (x.fillna(91) <= 30).mean())
print("  chance a sale starts within 30 days, by how often it went on sale last year:\n", spy.round(2).to_string())
