"""'I want this product today.' Compare strategies on the TEST half (max wait 60 days).
Savings are vs buying immediately; positive = saved money."""
import json, numpy as np, pandas as pd
from model import predict, F
df = pd.read_pickle("buywait_rows.pkl"); M = json.load(open("buywait_model.json"))
df["p30"] = predict(M["beaten30"], df[F].values.astype(float))
def run(sub, rule, max_wait=60):
    res = []
    for pid, g in sub.groupby("pid"):
        g = g.sort_values("t").reset_index(drop=True); T = g.t.values
        for i in range(len(g)):
            if T[i] + np.timedelta64(max_wait, "D") > T[-1]: break
            p0 = g.price[i]; j = i
            while T[j] < T[i] + np.timedelta64(max_wait, "D") and not rule(g.iloc[j]): j += 1
            res.append(((p0 - g.price[j]) / p0, (T[j] - T[i]) / np.timedelta64(1, "D"), g.price[j] > p0 * 1.005))
    r = np.array(res); return dict(saved=r[:, 0].mean(), median_saved=np.median(r[:, 0]), days=r[:, 1].mean(), paid_more=r[:, 2].mean(), n=len(r))
def oracle(sub, max_wait=60):
    out = []
    for pid, g in sub.groupby("pid"):
        g = g.sort_values("t").reset_index(drop=True); T = g.t.values
        for i in range(len(g)):
            if T[i] + np.timedelta64(max_wait, "D") > T[-1]: break
            w = g.price[(T >= T[i]) & (T <= T[i] + np.timedelta64(max_wait, "D"))]; out.append((g.price[i] - w.min()) / g.price[i])
    return np.mean(out)
for half, name in ((0, "train half (used to choose the threshold)"), (1, "TEST half (unseen products)")):
    sub = df[df.half == half]
    print(f"\n== {name}: {sub.pid.nunique()} products")
    print(f"  perfect hindsight (best price within 60 days): saves {oracle(sub):.1%}")
    rules = {
        "buy now (baseline)": lambda r: True,
        "wait for any sale (>=7% under usual)": lambda r: r.vs_typ >= 0.07,
        "wait for its typical sale price": lambda r: r.vs_sale >= -0.01,
        "wait for verdict Good/Exceptional": lambda r: r.verdict in ("GOOD", "EXCEPTIONAL"),
    }
    for th in (0.20, 0.25, 0.30):
        rules[f"model: buy when chance of cheaper <{th:.0%}"] = (lambda th: lambda r: r.p30 < th)(th)
    rules["combined: at/below typical sale price AND chance <30%"] = lambda r: r.vs_sale >= -0.01 and r.p30 < 0.30
    for k, f in rules.items():
        x = run(sub, f); print(f"  {k:55} saves {x['saved']:5.1%} (median {x['median_saved']:4.1%}), waits {x['days']:4.1f} d, ends up paying more {x['paid_more']:4.0%}")
