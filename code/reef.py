"""ReefAPI client. The key is injected by the network proxy; every raw response is cached to disk."""
import json, os, time, hashlib, urllib.request, urllib.error
CACHE = "/home/user/deal-research/reef"
LOG = CACHE + "/calls.log"
def call(action, cache=True, **params):
    params.setdefault("country", "no")
    key = hashlib.md5(json.dumps([action, params], sort_keys=True).encode()).hexdigest()[:12]
    f = f"{CACHE}/{action}_{key}.json"
    if cache and os.path.exists(f): return json.load(open(f))
    req = urllib.request.Request(f"https://api.reefapi.com/prisjakt/v1/{action}", data=json.dumps(params).encode(),
        headers={"content-type": "application/json", "x-api-key": "proxy-injected",
                 "User-Agent": "personal-deal-research/0.1"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=90) as r: body = r.read().decode(); status = r.status
    except urllib.error.HTTPError as e: body = e.read().decode(); status = e.code
    d = json.loads(body) if body.strip().startswith("{") else {"raw": body}
    d["_status"], d["_secs"], d["_fetched"] = status, round(time.time() - t0, 1), time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(LOG, "a") as lg: lg.write(json.dumps({"t": d["_fetched"], "action": action, "params": params,
        "status": status, "secs": d["_secs"], "meta": d.get("meta")}) + "\n")
    if status == 200 and d.get("ok"): json.dump(d, open(f, "w"), ensure_ascii=False)
    return d
