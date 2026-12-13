"""Alerts for products in your lists. Built to stay quiet and only fire when jumping on a price makes sense.

A deal alert needs all of (tuned on 120 products with years of history, research/alerts_study*.py):
- the price is at least 25% below the product's usual price (median of the past year; 20% / 30% for the
  "more" / "fewer" settings);
- it is rare: the product was this cheap (within 2%) on at most 5% of days in the past year;
- if the product has dipped 25%+ before in that year (it goes on deep sales routinely), the price must also
  beat its lowest price of the past year. A shoe that is "50% off" every month never alerts at 50%;
- at least 90 days of history, in stock.
In replay: about one alert per product every two years, 40-46% of them not beaten by more than 3% within six
months (4.5% of days by chance), median 18-25% below what waiting would have cost. Plus your own target price.
After an alert the product stays quiet for 30 days unless the price falls another 5%. Everything found in one
check goes out as one message, for free through ntfy and/or a Discord webhook."""
import json, logging, urllib.request
import numpy as np
from datetime import datetime, timezone, timedelta
from . import db, config
log = logging.getLogger("dealfinder")
RULES = {"target": "Reaches my target price", "good": "Becomes a rare, big drop",
         "drop": "Any drop of 10% or more (noisy)"}
DEFAULT_RULES = ["target", "good"]
LEVELS = {"more": (0.20, "More", 0.74), "balanced": (0.25, "Balanced", 0.55), "fewer": (0.30, "Fewer", 0.36)}  # (min drop, label, alerts/product-year in replay)
MAX_SEEN, MIN_HIST, DEEP = 0.05, 90, 0.25
COOLDOWN_DAYS, REALERT_DROP, TARGET_REARM, DROP = 30, 0.05, 1.03, 0.10

def level(): return LEVELS.get(db.get_setting("alert_level") or "balanced", LEVELS["balanced"])

def past_prices(pid):
    """Daily prices for the past year, today excluded (shop filters applied)."""
    from . import ingest
    s = ingest.series(pid).dropna()
    return s.values[-366:-1].astype(float) if len(s) > 1 else np.array([])

def _dips(mask):
    n, prev, gap = 0, False, 99
    for m in mask:
        if m and not prev and gap > 3: n += 1
        gap = 0 if m else gap + 1; prev = m
    return n

def rare_drop(h, price, min_drop=None):
    """Is today's price a big, rare drop for this product? Returns (yes, reason text)."""
    min_drop = level()[0] if min_drop is None else min_drop
    if len(h) < MIN_HIST or not price: return False, ""
    usual, low = float(np.median(h)), float(h.min())
    drop = 1 - price / usual
    seen = float((h <= price * 1.02).mean())
    routine = _dips(h <= usual * (1 - DEEP)) >= 1
    ok = drop >= min_drop - 1e-9 and seen <= MAX_SEEN and (not routine or price < low)
    why = f"{drop:.0%} below usual" + (", lowest in a year" if price < low else f", this low on {seen:.0%} of days")
    return ok, why

def kr(v): return f"{v:,.0f} kr".replace(",", " ")

def send(title, message, url=None):
    """Send to every configured channel. Returns a list of (channel, ok, info)."""
    out = []
    topic = (db.get_setting("ntfy_url") or "").strip()
    if topic:
        try:
            req = urllib.request.Request(topic, data=message.encode(), method="POST", headers={
                "Title": title.encode("utf-8").decode("latin-1", "ignore"), "Tags": "moneybag", **({"Click": url} if url else {})})
            urllib.request.urlopen(req, timeout=20).read(); out.append(("ntfy", True, ""))
        except Exception as e: out.append(("ntfy", False, str(e)[:120]))
    hook = (db.get_setting("discord_webhook") or "").strip()
    if hook:
        try:
            body = json.dumps({"content": f"**{title}**\n{message}" + (f"\n{url}" if url else "")}).encode()
            urllib.request.urlopen(urllib.request.Request(hook, data=body, method="POST",
                                   headers={"content-type": "application/json", "user-agent": config.UA}), timeout=20).read()
            out.append(("discord", True, ""))
        except Exception as e: out.append(("discord", False, str(e)[:120]))
    return out

def _state(c, pid):
    r = c.execute("SELECT a.price, a.verdict, a.metrics, p.name, p.in_stock FROM assessments a JOIN products p ON p.id=a.product_id "
                  "WHERE a.product_id=?", (pid,)).fetchone()
    if not r: return None
    m = json.loads(r["metrics"] or "{}")
    st = dict(price=r["price"], verdict=r["verdict"], in_stock=r["in_stock"], name=r["name"])
    st["good"], st["why"] = rare_drop(past_prices(pid), r["price"]) if r["in_stock"] != 0 else (False, "")
    return st

def _quiet(c, pid, price):
    """True while the product is in its cooldown after an earlier alert and has not fallen meaningfully since."""
    r = c.execute("SELECT t, price FROM alert_memo WHERE product_id=?", (pid,)).fetchone()
    if not r: return False
    recent = datetime.fromisoformat(r["t"]) > datetime.now(timezone.utc) - timedelta(days=COOLDOWN_DAYS)
    return recent and price > (r["price"] or 0) * (1 - REALERT_DROP)

def check_all():
    """Compare each list item with its last known state; collect conditions that just became true; send one message."""
    c = db.conn(); base = (db.get_setting("app_url") or "").rstrip("/"); found = {}
    now_t = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for it in c.execute("SELECT * FROM list_items ORDER BY list_id").fetchall():
        pid = it["product_id"]; now = _state(c, pid)
        if not now or now["verdict"] == "CHECK" or not now["price"]: continue
        prev = json.loads(it["state"]) if it["state"] else None
        rules = json.loads(it["rules"] or "[]"); p = now["price"]; tgt = it["target_price"]
        # states saved by the older alert code have no "good"/"armed": treat them as unchanged, so updating sends no burst
        armed = prev.get("armed", not (tgt and prev.get("price") and prev["price"] <= tgt)) if prev else True
        good = now["good"]; hits = []
        if prev:
            q = prev.get("price")
            if "target" in rules and tgt and p <= tgt and armed: hits.append(("target", f"at or below your target of {kr(tgt)}"))
            was = prev.get("good", good) if prev.get("v") == 2 else good     # first check on the new rule: record only
            if "good" in rules and good and not was:
                hits.append(("good", now["why"]))
            if "drop" in rules and q and p <= q * (1 - DROP): hits.append(("drop", f"down {(q - p) / q:.0%} since the last check"))
        if tgt and p <= tgt: armed = False
        elif tgt and p >= tgt * TARGET_REARM: armed = True
        if hits and pid not in found and not _quiet(c, pid, p):
            found[pid] = (it, now, hits)
        c.execute("UPDATE list_items SET state=? WHERE list_id=? AND product_id=?",
                  (json.dumps(dict(price=p, verdict=now["verdict"], good=good, armed=armed, v=2)), it["list_id"], pid))
    if found:
        lines = []
        for pid, (it, now, hits) in found.items():
            lines.append(f"{now['name'][:60]}: {kr(now['price'])} · " + ", ".join(h[1] for h in hits)
                         + (f"\n{base}/product/{pid}" if base else ""))
        if len(lines) == 1:
            it, now, hits = next(iter(found.values())); title, msg = lines[0].split(" · ", 1)[0], lines[0].split(" · ", 1)[1]
        else:
            title = f"{len(lines)} deals on your lists"; shown = lines[:8]
            msg = "\n\n".join(shown) + (f"\n\n+{len(lines) - 8} more on the Lists page" if len(lines) > 8 else "")
        ok = any(r[1] for r in send(title, msg, f"{base}/product/{next(iter(found))}" if base and len(lines) == 1 else (f"{base}/mine" if base else None)))
        for pid, (it, now, hits) in found.items():
            c.execute("INSERT OR REPLACE INTO alert_memo VALUES(?,?,?)", (pid, now_t, now["price"]))
            c.execute("INSERT INTO alerts_log VALUES(?,?,?,?,?,?)", (now_t, pid, it["list_id"], ",".join(k for k, _ in hits),
                      f"{now['name'][:60]}: {kr(now['price'])} · " + ", ".join(h[1] for h in hits), int(ok)))
    c.commit(); return len(found)
