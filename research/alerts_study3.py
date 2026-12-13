import pandas as pd, numpy as np, warnings, alerts_study as S; warnings.filterwarnings("ignore")
df = S.build(365, 180); years = df.groupby("pid").t.size().sum() / 365
pids = sorted(df.pid.unique()); half = {p: i % 2 for i, p in enumerate(pids)}
shoes = df[df.cat == "Løpesko"]; ys = shoes.groupby("pid").t.size().sum() / 365
def run(name, f, cool=14):
    S.COOL = cool
    a = S.score(df, f(df).values, years); h = [S.score(df[df.pid.map(half)==k], f(df[df.pid.map(half)==k]).values,
                                                       df[df.pid.map(half)==k].groupby('pid').t.size().sum()/365) for k in (0,1)]
    sh = S.score(shoes, f(shoes).values, ys)
    print(f"{name:44s} {a['per_year']:.2f}/yr prec {a['precision']:.0%} save {a['save']:.0%} recall {a['recall']:.0%} | halves {h[0]['precision']:.0%}/{h[1]['precision']:.0%} | shoes {sh['per_year']:.1f}/yr prec {sh['precision']:.0%}")
run("A 25% + seen<=5%", lambda d: (d["drop"]>=.25)&(d.seen<=.05))
run("A + cooldown 30d", lambda d: (d["drop"]>=.25)&(d.seen<=.05), 30)
run("A + cooldown 60d", lambda d: (d["drop"]>=.25)&(d.seen<=.05), 60)
for m in (0, .03, .05, .08, .10):
    for D in (.15, .20, .25):
        run(f"B {D:.0%} + beats routine sale (p10) by {m:.0%}", lambda d, D=D, m=m: (d["drop"]>=D)&(d.vs_f10>=m))
        run(f"B {D:.0%} + beats p10 by {m:.0%}, cool 30", lambda d, D=D, m=m: (d["drop"]>=D)&(d.vs_f10>=m), 30)
for x in (0, .03, .05):
    run(f"C 20% + beats past-year low by {x:.0%}, cool 30", lambda d, x=x: (d["drop"]>=.20)&(d.vs_low>=x), 30)
