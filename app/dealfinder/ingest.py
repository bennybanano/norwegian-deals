"""Getting data in: nightly category refresh, history backfill, on-demand lookups, and scoring."""
import json, logging, traceback
from datetime import datetime, timezone, timedelta
import pandas as pd
from . import db, reef, analysis
log = logging.getLogger("dealfinder")
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")

# ---------------------------------------------------------------- storage helpers
def upsert_product(pid, **f):
    c = db.conn()
    c.execute("INSERT OR IGNORE INTO products(id) VALUES(?)", (pid,))
    f = {k: v for k, v in f.items() if v is not None}
    if f: c.execute(f"UPDATE products SET {', '.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), pid))

def store_history(pid, data):
    c = db.conn(); n = 0
    for p in data.get("points") or []:
        c.execute("INSERT OR IGNORE INTO points VALUES(?,?,?,?,?,?)", (pid, p["date"], float(p["price"]),
                  (p.get("shop") or {}).get("name"), 1 if p.get("member_price") else 0, "history")); n += 1
    upsert_product(pid, history_fetched_at=now(), history_starts=data.get("history_starts"))
    c.commit(); return n

def fetch_history(pid, time_range="all"):
    return store_history(pid, reef.call("price_history", product_id=int(pid), time_range=time_range))

def add_snapshot(pid, price):
    """Today's market-lowest price from the category page; stored only when it differs from the last known point."""
    c = db.conn()
    last = c.execute("SELECT price FROM points WHERE product_id=? ORDER BY date DESC LIMIT 1", (pid,)).fetchone()
    if price and (not last or abs(last["price"] - price) > 0.5):
        c.execute("INSERT OR IGNORE INTO points VALUES(?,?,?,?,?,?)", (pid, now(), float(price), None, 0, "snapshot"))

def points(pid):
    return [dict(date=r["date"], price=r["price"], shopName=r["shop"], member=r["member"])
            for r in db.conn().execute("SELECT * FROM points WHERE product_id=? ORDER BY date", (pid,))]

# ---------------------------------------------------------------- scoring
def series(pid, excluded=None):
    excluded = set(db.get_setting("excluded_shops", [])) if excluded is None else excluded
    return analysis.clean(analysis.to_daily(points(pid), price_div=1.0, exclude_shops=excluded))[0]

def assess_product(pid, excluded=None):
    excluded = set(db.get_setting("excluded_shops", [])) if excluded is None else excluded
    pts = points(pid)
    s, n_bad = analysis.clean(analysis.to_daily(pts, price_div=1.0, exclude_shops=excluded))
    c = db.conn()
    if s.empty or s.dropna().empty:
        c.execute("DELETE FROM assessments WHERE product_id=?", (pid,)); return None
    a = analysis.assess(s)
    kept = [p for p in pts if p["shopName"] not in excluded]
    member = bool(kept and kept[-1]["member"])
    if n_bad: a.reasons.append(f"Ignored {n_bad} day(s) of implausibly low prices (likely a mismatched offer)")
    if member: a.reasons.append("Current lowest price requires the shop's membership club")
    m = a.metrics; typical = m.get("typical"); ref = m.get("ref") or typical
    c.execute("INSERT OR REPLACE INTO assessments VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (pid, now(), a.price, a.verdict,
              a.score, a.confidence, m.get("vs_ref"), typical, (ref - a.price) if ref else None, m.get("days"),
              int(member), json.dumps(a.reasons, ensure_ascii=False), json.dumps(m, default=float)))
    return a

def assess_all():
    excluded = set(db.get_setting("excluded_shops", []))
    ids = [r["id"] for r in db.conn().execute("SELECT id FROM products")]
    for pid in ids:
        try: assess_product(pid, excluded)
        except Exception: log.exception("assess %s", pid)
    db.conn().commit(); return len(ids)

# ---------------------------------------------------------------- nightly refresh
def refresh_category(cat_id, pages):
    seen = []
    for page in range(1, pages + 1):
        d = reef.call("category", category_id=int(cat_id), page=page)
        cat = d.get("category") or {}
        if isinstance(cat, dict) and cat.get("name"):
            db.conn().execute("UPDATE categories SET name=? WHERE id=?", (cat["name"], cat_id))
        for r in d.get("results") or []:
            if r.get("row_type", "product") != "product": continue
            pid = int(r["product_id"])
            upsert_product(pid, name=r.get("title"), brand=r.get("brand"), category_id=cat_id, image=r.get("image"),
                           url=r.get("url"), rank_in_category=r.get("popularity_rank_in_category"), rating=r.get("rating"),
                           rating_count=r.get("rating_count"), offer_count=r.get("offer_count"),
                           lowest_price=r.get("lowest_price"), last_seen=now())
            add_snapshot(pid, r.get("lowest_price")); seen.append(pid)
        if not d.get("has_more"): break
    db.conn().execute("UPDATE categories SET last_refresh=? WHERE id=?", (now(), cat_id)); db.conn().commit()
    return seen

def nightly(pages=None):
    from . import config
    pages = pages or config.PAGES_PER_CATEGORY
    t0 = now(); summary = {"categories": 0, "products_seen": 0, "backfilled": 0, "resynced": 0, "errors": []}
    c = db.conn()
    for cat in c.execute("SELECT id FROM categories WHERE tracked=1").fetchall():
        try: summary["products_seen"] += len(refresh_category(cat["id"], pages)); summary["categories"] += 1
        except reef.BudgetExceeded as e: summary["errors"].append(str(e)); break
        except Exception as e: summary["errors"].append(f"category {cat['id']}: {e}")
    # products never backfilled: full history (2 credits each), most popular first
    for r in c.execute("SELECT id FROM products WHERE history_fetched_at IS NULL ORDER BY rank_in_category").fetchall():
        try: fetch_history(r["id"]); summary["backfilled"] += 1
        except reef.BudgetExceeded as e: summary["errors"].append(str(e)); break
        except Exception as e: summary["errors"].append(f"history {r['id']}: {e}")
    # products whose lowest price is set by an excluded shop (phones): the category price is not usable,
    # so re-pull shop-attributed history weekly
    excluded = set(db.get_setting("excluded_shops", []))
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    for r in c.execute("SELECT id FROM products WHERE history_fetched_at < ?", (week_ago,)).fetchall():
        last = c.execute("SELECT shop FROM points WHERE product_id=? AND source='history' ORDER BY date DESC LIMIT 1",
                         (r["id"],)).fetchone()
        if last and last["shop"] in excluded:
            try: fetch_history(r["id"], "3m"); summary["resynced"] += 1
            except reef.BudgetExceeded as e: summary["errors"].append(str(e)); break
            except Exception as e: summary["errors"].append(f"resync {r['id']}: {e}")
    summary["assessed"] = assess_all()
    c.execute("INSERT INTO runs VALUES(?,?,?)", (t0, now(), json.dumps(summary, ensure_ascii=False))); c.commit()
    log.info("nightly done: %s", summary); return summary

# ---------------------------------------------------------------- on demand
def lookup(pid):
    """Add any Prisjakt product (3 credits: details + full history)."""
    p = reef.call("product", product_id=int(pid)).get("product") or {}
    cat = p.get("category") or {}; rank = p.get("popularity_rank") or {}
    cid = int(cat["category_id"]) if cat.get("category_id") else None
    if cid: db.conn().execute("INSERT OR IGNORE INTO categories(id, name, tracked) VALUES(?,?,0)", (cid, cat.get("name")))
    upsert_product(int(pid), name=p.get("title"), brand=(p.get("brand") or {}).get("name"), category_id=cid,
                   image=p.get("image"), url=p.get("url"), rank_in_category=rank.get("in_category"),
                   rating=p.get("rating"), rating_count=p.get("rating_count"), offer_count=p.get("offer_count"),
                   lowest_price=p.get("lowest_price"), last_seen=now())
    fetch_history(int(pid)); assess_product(int(pid)); db.conn().commit()

def search_remote(q):
    return reef.call("search", query=q).get("results") or []

def offers(pid, max_age_h=6):
    c = db.conn(); r = c.execute("SELECT * FROM offers_cache WHERE product_id=?", (pid,)).fetchone()
    if r and datetime.fromisoformat(r["fetched_at"]) > datetime.now(timezone.utc) - timedelta(hours=max_age_h):
        return json.loads(r["data"]), r["fetched_at"]
    d = reef.call("offers", product_id=int(pid))
    c.execute("INSERT OR REPLACE INTO offers_cache VALUES(?,?,?)", (pid, now(), json.dumps(d, ensure_ascii=False))); c.commit()
    return d, now()

def resolve_category(text):
    """Accept a Prisjakt category id or a prisjakt.no/c/... link (resolved from the public category page, free)."""
    import re, urllib.request
    from . import config
    text = text.strip()
    if text.isdigit(): return int(text), None
    m = re.search(r"prisjakt\.no/c/([\w\-]+)", text)
    if not m: raise ValueError("Paste a category number or a prisjakt.no/c/... link")
    req = urllib.request.Request(f"https://www.prisjakt.no/c/{m.group(1)}", headers={"User-Agent": config.UA})
    h = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace").replace('\\"', '"')
    cid = re.search(r'"categories":\[\{"id":"(\d+)"\}\]', h); name = re.search(r"<h1[^>]*>(.*?)</h1>", h)
    if not cid: raise ValueError("Could not find the category number on that page")
    return int(cid.group(1)), re.sub("<[^>]+>", "", name.group(1)) if name else None
