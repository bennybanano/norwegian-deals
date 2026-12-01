import json, reef, pandas as pd
data = json.load(open("../data_prisjakt_3m.json"))
ids = ["6219512","5334714","8200163","5877820","13101596","14969878","12209665","13151257","15417587","13508897","16030853","15936867"]
out = {}
for pid in ids:
    d = reef.call("price_history", product_id=int(pid), time_range="all")
    if d.get("_status") != 200: print(pid, "ERR", d.get("_status"), str(d)[:200]); continue
    h = d["data"]; out[pid] = h
    rp = {(p["date"][:10], p["price"]) for p in h["points"]}
    ep = {(x["date"][:10], round(x["price"] / 100)) for x in data[pid]["history"]}
    lo = min(e[0] for e in ep)
    rp3 = {x for x in rp if x[0] >= lo}
    df = pd.DataFrame(h["points"]); df["d"] = pd.to_datetime(df.date)
    gaps = df.d.diff().dt.days
    print(f"{pid:9} pts={h['count']:4} starts={h['history_starts'][:10]} updated={h['history_updated'][:16]} "
          f"| last-3m match: {len(rp3 & ep)}/{len(ep)} embedded, {len(rp3 - ep)} extra | max gap {int(gaps.max())}d | {data[pid]['name'][:32]}")
json.dump(out, open("../reef_history_all.json", "w"), ensure_ascii=False)
