import json, numpy as np, pandas as pd, warnings, alerts_study as S; warnings.filterwarnings("ignore")
def eps(mask):
    n, prev, gap = 0, False, 99
    for m in mask:
        if m and not prev and gap > 3: n += 1
        gap = 0 if m else gap + 1; prev = m
    return n
def build():
    d = json.load(open("../validation_histories.json")); rows = []
    for pid, v in d.items():
        s = S.series(v); x = s.values.astype(float); n = len(x)
        if n < 180 + S.AHEAD + 30: continue
        for t in range(180, n - S.AHEAD):
            h = x[max(0, t-365):t]; p = x[t]; fut = x[t+1:t+1+S.AHEAD]; typ = np.median(h)
            rows.append((pid, v["category"], t, p, 1-p/typ, 1-p/h.min(), (h <= p*1.02).mean(),
                         eps(h <= typ*(1-0.25)), eps(h <= typ*(1-0.15)),
                         fut.min() >= p*0.97 and (fut <= p*1.02).mean() <= 0.10, 1-p/np.median(fut)))
    return pd.DataFrame(rows, columns=["pid","cat","t","p","drop","vs_low","seen","deep25","deep15","worth","save_vs_wait"])
df = build(); df.to_pickle("alerts_rows.pkl")
years = df.groupby("pid").t.size().sum()/365; pids = sorted(df.pid.unique()); half = {p:i%2 for i,p in enumerate(pids)}
shoes = df[df.cat=="Løpesko"]
def run(name, f, cool=30):
    S.COOL = cool
    a = S.score(df, f(df).values, years)
    h = [S.score(g, f(g).values, g.groupby('pid').t.size().sum()/365) for g in (df[df.pid.map(half)==k] for k in (0,1))]
    sh = S.score(shoes, f(shoes).values, shoes.groupby('pid').t.size().sum()/365)
    print(f"{name:52s} {a['per_year']:.2f}/yr prec {a['precision']:.0%} save {a['save']:.0%} recall {a['recall']:.0%} | halves {h[0]['precision']:.0%}/{h[1]['precision']:.0%} | shoes {sh['per_year']:.1f}/yr {sh['precision']:.0%}")
    return a
print("product-days where the product had 2+ dips of 25%+ in the past year:", f"{(df.deep25>=2).mean():.0%}", "| shoes:", f"{(shoes.deep25>=2).mean():.0%}")
for D in (.20, .25, .30):
    for r in (.03, .05, .10):
        for k in (1, 2, 3):
            run(f"{D:.0%} drop, seen<={r:.0%}, routine(deep>={k}) must beat low",
                lambda d, D=D, r=r, k=k: (d["drop"]>=D)&(d.seen<=r)&((d.deep25<k)|(d.vs_low>=0)))
