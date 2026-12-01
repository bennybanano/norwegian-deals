import numpy as np, pandas as pd, json
df = pd.read_pickle("buywait_rows.pkl")
F = ["vs_typ", "vs_sale", "rarity", "sales_per_year", "due", "drift", "ly", "run", "short_hist"]
def fit(X, y, l2=1.0, iters=3000, lr=0.1):
    mu, sd = X.mean(0), X.std(0) + 1e-9; Z = (X - mu) / sd; Z = np.c_[np.ones(len(Z)), Z]; w = np.zeros(Z.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z @ w)); g = Z.T @ (p - y) / len(y) + l2 * np.r_[0, w[1:]] / len(y); w -= lr * g * 10
    return dict(mu=mu.tolist(), sd=sd.tolist(), w=w.tolist(), features=F)
def predict(model, X):
    Z = (X - np.array(model["mu"])) / np.array(model["sd"]); Z = np.c_[np.ones(len(Z)), Z]
    return 1 / (1 + np.exp(-Z @ np.array(model["w"])))
def auc(y, p):
    o = np.argsort(p); y = np.asarray(y)[o]; n1 = y.sum(); n0 = len(y) - n1
    return (np.cumsum(1 - y)[y == 1].sum()) / (n1 * n0)
tr, te = df[df.half == 0], df[df.half == 1]
out = {}
for label in ["beaten30", "beaten60"]:
    mdl = fit(tr[F].values.astype(float), tr[label].values.astype(float)); out[label] = mdl
    p = predict(mdl, te[F].values.astype(float)); y = te[label].values.astype(float)
    base = tr[label].mean()
    print(f"\n== {label}: test base rate {y.mean():.0%} | AUC {auc(y, p):.3f} | Brier {np.mean((p-y)**2):.3f} vs {np.mean((base-y)**2):.3f} (always base rate)")
    te2 = te.assign(p=p); te2["bin"] = pd.cut(te2.p, [0, .15, .25, .35, .5, .65, 1])
    print(te2.groupby("bin", observed=True).agg(days=("p", "size"), predicted=("p", "mean"), actual=(label, "mean")).round(2).to_string())
    print("weights:", {f: round(w, 2) for f, w in zip(["bias"] + F, mdl["w"])})
# existing verdict as a predictor, for comparison
v = te.groupby("verdict").agg(days=("beaten30", "size"), beaten30=("beaten30", "mean"), save60=("save60", "median")).round(3)
print("\nCurrent verdicts on the test half:\n", v.to_string())
json.dump(out, open("buywait_model.json", "w"), indent=1)
