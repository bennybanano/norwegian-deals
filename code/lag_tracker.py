"""Track how long Prisjakt takes to reflect the shop price changes left pending by freshness_monitor.
Free path: Prisjakt product page (robots-allowed), parsed from the visible offer list. When the page
matches the shop, confirm once with ReefAPI (1 credit). Usage: python3 lag_tracker.py <hours> <interval_min>"""
import json, re, sys, time, html as H, urllib.request, reef, shops
STATE = "/home/user/deal-research/freshness_state.json"; LOG = "/home/user/deal-research/freshness_events.jsonl"
UA = "personal-deal-research/0.1 (non-commercial test)"
hours, every = float(sys.argv[1]), float(sys.argv[2])
def log(**e):
    e["t"] = time.strftime("%Y-%m-%dT%H:%M:%S"); s = json.dumps(e, ensure_ascii=False)
    open(LOG, "a").write(s + "\n"); print(s, flush=True)
def pj_offers(pid):
    """All offer rows on the Prisjakt product page (robots-allowed): {shop: [prices]} for new-condition offers."""
    import pjnu
    req = urllib.request.Request(f"https://www.prisjakt.no/product.php?p={pid}", headers={"User-Agent": UA})
    h = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace"); time.sleep(3)
    s = pjnu._unescape_rsc(h); i = s.find('"offerRows":['); out = {}
    for r in (pjnu._grab_array(s[i:], "offerRows") if i >= 0 else []):
        if r.get("condition") == "New" and isinstance(r.get("shop"), dict):
            out.setdefault(r["shop"]["name"], []).append(float(r["price"]["amount"]))
    return out
OLD = {}                                         # (pid, shop) -> sale price before the change, from the event log
for l in open(LOG):
    e = json.loads(l)
    if e["kind"] == "shop_change": OLD.setdefault((e["pid"], e["shop"]), e["old"])
end = time.time() + hours * 3600
log(kind="lag_start", hours=hours, every_min=every)
while time.time() < end:
    t0 = time.time(); panel = json.load(open(STATE)); left = 0
    for k, st in panel.items():
        if not st.get("pending") or st.get("pj_seen"): continue
        pid, shop, url = k.split("|", 2)
        tr = shops.check(url)
        if tr["price"] and abs(tr["price"] - st["truth"]) > 1:
            log(kind="shop_change_again", pid=pid, shop=shop, old=st["truth"], new=tr["price"]); st["truth"] = tr["price"]
        try: offs = pj_offers(pid).get(shop, [])
        except Exception as e: log(kind="pj_error", pid=pid, err=str(e)[:80]); left += 1; continue
        old = OLD.get((pid, shop))
        if any(abs(p - st["truth"]) <= 1 for p in offs) and not any(abs(p - old) <= 1 for p in offs if old):
            lag = round((time.time() - st["pending"]) / 60)
            ps, _ = [o["price"] for o in (reef.call("offers", cache=False, product_id=int(pid)).get("data") or {}).get("offers", [])
                     if o["shop"]["name"] == shop and o["condition"] == "new"], None
            log(kind="pj_caught_up", pid=pid, shop=shop, price=st["truth"], old=old, lag_min_after_detect=lag,
                reef_agrees=any(abs(p - st["truth"]) <= 1 for p in ps), reef=ps)
            st["pj_seen"] = time.time()
        else:
            left += 1
    json.dump(panel, open(STATE, "w"))
    log(kind="lag_cycle", secs=round(time.time() - t0), still_pending=left)
    if left == 0: break
    time.sleep(max(0, min(every * 60 - (time.time() - t0), end - time.time())))
log(kind="lag_end")
