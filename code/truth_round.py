"""One accuracy round: for each product, compare shop's own page vs ReefAPI (Prisjakt) vs prisjakten.no."""
import json, sys, time, re, difflib, reef, pj, shops
from analysis import EXCLUDE_SHOPS
SHOPS = {"Power": "power.no", "Elkjøp": "elkjop.no", "Komplett": "komplett.no"}
data = json.load(open("../data_prisjakt_3m.json"))
links_f = "../truth_links.json"
try: links = json.load(open(links_f))
except FileNotFoundError: links = {}
def norm(s): return re.sub(r"[^a-z0-9 ]", " ", s.lower().replace("&quot;", ""))
def find_links(pid, name):
    """Direct shop URLs via prisjakten.no (it stores shop URLs). Keep only close name matches."""
    out = {}
    try: res = pj.search(name[:60])["results"][:6]
    except Exception: return out
    for r in res:
        if not r["offer_count"] or difflib.SequenceMatcher(None, norm(name), norm(r["name"])).ratio() < 0.55: continue
        try: p = pj.product(r["id"])
        except Exception: continue
        for o in p["offers"]:
            for shop, dom in SHOPS.items():
                if dom in (o.get("url") or "") and shop not in out:
                    out[shop] = {"url": o["url"], "pjten_name": p["name"], "pjten_price": o["price"], "pjten_checked": o["checked_at"]}
    return out
round_id = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%H%M")
rows = []
for pid, d in data.items():
    name = d["name"].replace("&quot;", '"')
    if pid not in links: links[pid] = find_links(pid, name); json.dump(links, open(links_f, "w"), ensure_ascii=False)
    if not links[pid]: continue
    offers = reef.call("offers", cache=False, product_id=int(pid))
    roffers = (offers.get("data") or {}).get("offers", [])
    for shop, L in links[pid].items():
        ro = [o for o in roffers if o["shop"]["name"] == shop and o["condition"] == "new"]
        truth = shops.check(L["url"])
        # refresh prisjakten price for this exact listing
        rows.append(dict(round=round_id, pid=pid, product=name, shop=shop, url=L["url"],
            truth_price=truth["price"], truth_avail=truth["availability"], truth_http=truth["http"], truth_t=truth["checked"],
            reef_prices=[o["price"] for o in ro], reef_stock=[o["stock_status"] for o in ro],
            reef_t=(offers.get("meta") or {}).get("fetched_at"), reef_cache=(offers.get("meta") or {}).get("cache_hit"),
            pjten_price=L["pjten_price"], pjten_checked=L["pjten_checked"], pjten_name=L["pjten_name"]))
        print(f"{shop:8} truth={truth['price']} reef={[o['price'] for o in ro]} pjten={L['pjten_price']} | {name[:40]}", flush=True)
with open("../truth_rounds.jsonl", "a") as f:
    for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
