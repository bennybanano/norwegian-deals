"""Measure how fast shop price changes reach ReefAPI (Prisjakt) and prisjakten.no.

Every 30 min: read each shop page (ground truth). On a truth change, poll ReefAPI for that product each
cycle until it reports the new price -> lag. Full ReefAPI pass every 4th cycle (2 h). Logs JSONL events.
Usage: python3 freshness_monitor.py <hours>
"""
import json, sys, time, reef, shops, pj
LOG = "/home/user/deal-research/freshness_events.jsonl"
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 6
FULL_EVERY = int(sys.argv[2]) if len(sys.argv) > 2 else 4
rows = [json.loads(l) for l in open("/home/user/deal-research/truth_rounds.jsonl")]
# fixed panel: every (pid, shop, url) with a valid comparison in round 1 (truth matched a Reef offer once)
panel = {}
for r in rows:
    if r["truth_price"] and r["reef_prices"] and any(abs(p - r["truth_price"]) <= 1 for p in r["reef_prices"]):
        panel[(r["pid"], r["shop"], r["url"])] = {"truth": r["truth_price"], "reef": r["truth_price"], "pending": None}
STATE = "/home/user/deal-research/freshness_state.json"
import os
if os.path.exists(STATE):                       # continue from the previous run: keep truth + pending timers
    for k, v in json.load(open(STATE)).items():
        key = tuple(k.split("|", 2))
        if key in panel: panel[key] = v
def save_state(): json.dump({"|".join(k): v for k, v in panel.items()}, open(STATE, "w"))
def log(**e):
    e["t"] = time.strftime("%Y-%m-%dT%H:%M:%S"); open(LOG, "a").write(json.dumps(e, ensure_ascii=False) + "\n")
    print(json.dumps(e, ensure_ascii=False), flush=True)
def reef_price(pid, shop):
    d = reef.call("offers", cache=False, product_id=int(pid))
    ps = [o["price"] for o in (d.get("data") or {}).get("offers", []) if o["shop"]["name"] == shop and o["condition"] == "new"]
    return ps, d.get("_status")
log(kind="start", panel=len(panel), hours=hours)
GC = STATE + ".cycles"                          # global cycle counter across runs
gcycle = int(open(GC).read()) if os.path.exists(GC) else 0
cycle, end = 0, time.time() + hours * 3600
while time.time() < end:
    t0 = time.time(); errors = 0
    for key, st in panel.items():
        pid, shop, url = key
        tr = shops.check(url)
        if tr["price"] is None: errors += 1; log(kind="truth_error", pid=pid, shop=shop, http=tr["http"]); continue
        if abs(tr["price"] - st["truth"]) > 1:
            if cycle == 0 and not os.path.exists(STATE + ".seeded"):   # first ever cycle: re-seed, don't time it
                log(kind="seed_change", pid=pid, shop=shop, old=st["truth"], new=tr["price"])
                st["truth"] = tr["price"]
            else:
                log(kind="shop_change", pid=pid, shop=shop, old=st["truth"], new=tr["price"], avail=tr["availability"])
                st["truth"] = tr["price"]; st["pending"] = st["pending"] or time.time()
        need = st["pending"] is not None or gcycle % FULL_EVERY == 0
        if need:
            ps, http = reef_price(pid, shop)
            ok = any(abs(p - st["truth"]) <= 1 for p in ps)
            if st["pending"] and ok:
                log(kind="reef_caught_up", pid=pid, shop=shop, price=st["truth"], lag_min=round((time.time() - st["pending"]) / 60))
                st["pending"] = None
            elif not ok:
                log(kind="reef_differs", pid=pid, shop=shop, truth=st["truth"], reef=ps, http=http,
                    pending_min=round((time.time() - st["pending"]) / 60) if st["pending"] else None)
                if not st["pending"]: st["pending"] = time.time()   # a change we missed between cycles
    save_state(); open(STATE + ".seeded", "w").write("1")
    log(kind="cycle_done", cycle=cycle, secs=round(time.time() - t0), truth_errors=errors,
        pending=sum(1 for s in panel.values() if s["pending"]))
    cycle += 1; gcycle += 1; open(GC, "w").write(str(gcycle))
    time.sleep(max(0, min(1800 - (time.time() - t0), end - time.time())))
log(kind="end", cycles=cycle)
