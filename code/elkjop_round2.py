import json, re, sys, time, reef, shops
raw = json.load(open("../shop_links_raw.json"))[sys.argv[3] if len(sys.argv)>3 else "elkjop"]
map_f = "../elkjop_map.json"
try: mp = json.load(open(map_f))
except FileNotFoundError: mp = {}
round_id = sys.argv[1]; limit = int(sys.argv[2]) if len(sys.argv) > 2 else 25
rows = []
for path in raw[:limit]:
    url = "https://www.elkjop.no" + path
    t = shops.check(url); st, body = None, None
    if path not in mp:                       # first time: barcode -> Prisjakt product id via ReefAPI search
        _, body = shops.fetch(url)
        g = re.search(r'"gtin1?3?"\s*:\s*"(\d{8,14})"', body)
        pid = None
        if g:
            s = reef.call("search", query=g.group(1))
            hits = [r for r in (s.get("data") or {}).get("rows", s.get("data", {}).get("results", [])) or [] if r.get("product_id")]
            pid = hits[0]["product_id"] if hits else None
            mp[path] = {"gtin": g.group(1), "pid": pid, "title": hits[0].get("title") if hits else None}
        else: mp[path] = {"gtin": None, "pid": None}
        json.dump(mp, open(map_f, "w"), ensure_ascii=False)
    m = mp[path]
    if not m.get("pid"): print("no prisjakt match", path[-60:]); continue
    off = reef.call("offers", cache=False, product_id=m["pid"])
    ro = [o for o in (off.get("data") or {}).get("offers", []) if o["shop"]["name"] == "Elkjøp" and o["condition"] == "new"]
    rows.append(dict(round=round_id, pid=str(m["pid"]), product=m["title"], shop="Elkjøp", url=url, gtin=m["gtin"],
        truth_price=t["price"], truth_avail=t["availability"], truth_http=t["http"], truth_t=t["checked"],
        reef_prices=[o["price"] for o in ro], reef_stock=[o["stock_status"] for o in ro],
        reef_t=(off.get("meta") or {}).get("fetched_at"), reef_cache=(off.get("meta") or {}).get("cache_hit")))
    print(f"truth={t['price']} {t['availability']} reef={[o['price'] for o in ro]} {[o['stock_status'] for o in ro]} | {(m['title'] or '')[:50]}", flush=True)
with open("../truth_rounds.jsonl", "a") as f:
    for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
