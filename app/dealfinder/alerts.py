"""Alerts for products in your lists. Built to stay quiet:
- only a truly good deal alerts (rated good or exceptional, at least 10% below its usual price, 60+ days of
  history, in stock), or your own target price;
- each condition alerts once when it becomes true, and a target re-arms only after the price has gone 3% back up;
- after an alert, the product stays quiet for 14 days unless the price falls another 5% below the alerted price;
- everything found in one check goes out as one message.
Delivered for free through ntfy and/or a Discord webhook."""
import json, logging, urllib.request
from datetime import datetime, timezone, timedelta
from . import db, config
log = logging.getLogger("dealfinder")
RULES = {"target": "Reaches my target price", "good": "Becomes a truly good deal",
         "drop": "Any drop of 10% or more (noisy)"}
DEFAULT_RULES = ["target", "good"]
MIN_BELOW, MIN_DAYS, COOLDOWN_DAYS, REALERT_DROP, TARGET_REARM, DROP = 0.10, 60, 14, 0.05, 1.03, 0.10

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
    return dict(price=r["price"], verdict=r["verdict"], low=m.get("low"), vs_ref=m.get("vs_ref"), days=m.get("days") or 0,
                in_stock=r["in_stock"], name=r["name"])

def truly_good(s):
    """The bar for a deal alert: a rare price, clearly below usual, on a product with enough history to judge."""
    return (s["verdict"] in ("GOOD", "EXCEPTIONAL") and (s["vs_ref"] or 0) >= MIN_BELOW
            and s["days"] >= MIN_DAYS and s["in_stock"] != 0)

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
        good = truly_good(now); hits = []
        if prev:
            q = prev.get("price")
            if "target" in rules and tgt and p <= tgt and armed: hits.append(("target", f"at or below your target of {kr(tgt)}"))
            if "good" in rules and good and not prev.get("good", good):
                hits.append(("good", "lowest price seen" if now["low"] and p <= now["low"] * 1.001 and now["days"] >= 180
                             else f"{now['vs_ref']:.0%} below its usual price"))
            if "drop" in rules and q and p <= q * (1 - DROP): hits.append(("drop", f"down {(q - p) / q:.0%} since the last check"))
        if tgt and p <= tgt: armed = False
        elif tgt and p >= tgt * TARGET_REARM: armed = True
        if hits and pid not in found and not _quiet(c, pid, p):
            found[pid] = (it, now, hits)
        c.execute("UPDATE list_items SET state=? WHERE list_id=? AND product_id=?",
                  (json.dumps(dict(price=p, verdict=now["verdict"], good=good, armed=armed)), it["list_id"], pid))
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
