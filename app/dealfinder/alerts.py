"""Alerts for products in your lists: target price reached, became a good deal, new lowest price, big drop.
Delivered for free through ntfy (phone app, no account) and/or a Discord webhook. Edge-triggered: each
condition alerts once when it becomes true, not every check while it stays true."""
import json, logging, urllib.request
from datetime import datetime, timezone
from . import db, config
log = logging.getLogger("dealfinder")
RULES = {"target": "Reaches my target price", "good": "Becomes a good deal or 'buy now'",
         "low": "New lowest price", "drop": "Drops 5% or more"}
DEFAULT_RULES = ["target", "good", "low"]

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
    r = c.execute("SELECT a.price, a.verdict, a.metrics, p.name FROM assessments a JOIN products p ON p.id=a.product_id "
                  "WHERE a.product_id=?", (pid,)).fetchone()
    if not r: return None
    m = json.loads(r["metrics"] or "{}"); bw = m.get("bw") or {}
    return dict(price=r["price"], verdict=r["verdict"], advice=bw.get("advice"), low=m.get("low"),
                vs_ref=m.get("vs_ref"), name=r["name"])

def check_all():
    """Compare each list item with its last known state and send alerts for conditions that just became true."""
    c = db.conn(); base = (db.get_setting("app_url") or "").rstrip("/"); sent = 0; done = set()
    for it in c.execute("SELECT * FROM list_items ORDER BY list_id").fetchall():
        now = _state(c, it["product_id"])
        if not now or now["verdict"] == "CHECK": continue
        prev = json.loads(it["state"]) if it["state"] else None
        rules = json.loads(it["rules"] or "[]"); hits = []
        if prev:
            p, q = now["price"], prev.get("price")
            if "target" in rules and it["target_price"] and p <= it["target_price"] and (q is None or q > it["target_price"]):
                hits.append(("target", f"At or below your target of {kr(it['target_price'])}"))
            good_now = now["verdict"] in ("GOOD", "EXCEPTIONAL") or now["advice"] == "BUY"
            good_before = prev.get("verdict") in ("GOOD", "EXCEPTIONAL") or prev.get("advice") == "BUY"
            if "good" in rules and good_now and not good_before: hits.append(("good", "Now rated a good deal"))
            if "low" in rules and prev.get("low") and p < prev["low"] * 0.99 and (q is None or p < q): hits.append(("low", "Lowest price seen so far"))
            if "drop" in rules and q and p <= q * 0.95: hits.append(("drop", f"Down {(q - p) / q:.0%} since the last check"))
        if hits and it["product_id"] not in done:        # one message per product per check, even if in several lists
            done.add(it["product_id"])
            vs = f" ({now['vs_ref']:.0%} below usual)" if (now.get("vs_ref") or 0) >= 0.01 else ""
            title = f"{now['name'][:60]}: {kr(now['price'])}"
            msg = " · ".join(h[1] for h in hits) + vs
            res = send(title, msg, f"{base}/product/{it['product_id']}" if base else None)
            ok = any(r[1] for r in res)
            c.execute("INSERT INTO alerts_log VALUES(?,?,?,?,?,?)", (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      it["product_id"], it["list_id"], ",".join(k for k, _ in hits), f"{title} · {msg}", int(ok)))
            sent += 1
        c.execute("UPDATE list_items SET state=? WHERE list_id=? AND product_id=?",
                  (json.dumps({k: now[k] for k in ("price", "verdict", "advice", "low")}), it["list_id"], it["product_id"]))
    c.commit(); return sent
