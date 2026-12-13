"""Getting data in. Free by default: Prisjakt's public category and product pages (3 months of history per
product, then our own daily snapshots build the long history). ReefAPI is optional and only used when you ask
for a product's full multi-year history (2 prepaid credits)."""
import json, logging, re
from datetime import datetime, timezone, timedelta
from . import db, reef, analysis, pjpages, config
log = logging.getLogger("dealfinder")
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def ago(days): return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
def set_progress(text):
    db.conn().execute("INSERT OR REPLACE INTO progress VALUES(1, ?, ?)", (text, now())); db.conn().commit()

# ---------------------------------------------------------------- storage helpers
def upsert_product(pid, **f):
    c = db.conn(); c.execute("INSERT OR IGNORE INTO products(id) VALUES(?)", (pid,))
    f = {k: v for k, v in f.items() if v is not None}
    if f: c.execute(f"UPDATE products SET {', '.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), pid))

def _store_points(pid, pts, source):
    c = db.conn()
    for p in pts:
        c.execute("INSERT OR IGNORE INTO points VALUES(?,?,?,?,?,?)",
                  (pid, p["date"], float(p["price"]), p.get("shop"), 1 if p.get("member") else 0, source))

def store_reef_history(pid, data):
    _store_points(pid, [dict(date=p["date"], price=p["price"], shop=(p.get("shop") or {}).get("name"),
                             member=p.get("member_price")) for p in data.get("points") or []], "history")
    upsert_product(pid, history_fetched_at=now(), history_starts=data.get("history_starts")); db.conn().commit()

def add_snapshot(pid, price):
    """Today's lowest price from the category page; stored only when it differs from the last known point.
    Skipped when the current lowest comes from an excluded shop (e.g. operator phone prices)."""
    c = db.conn()
    last = c.execute("SELECT price, shop FROM points WHERE product_id=? ORDER BY date DESC LIMIT 1", (pid,)).fetchone()
    if last and last["shop"] in db.shop_filter(): return False
    # The category page does not say which shop has the lowest price, nor whether it is used or out of stock.
    # So a drop is never taken from it: the product page is read instead, which picks the cheapest new, in-stock
    # offer from a shop that is not ignored. (Rises are safe to store: they can never make a false deal.)
    if last and price and price < last["price"] * 0.98: return False
    if price and (not last or abs(last["price"] - price) > 0.5):
        c.execute("INSERT OR IGNORE INTO points VALUES(?,?,?,?,?,?)", (pid, now(), float(price), None, 0, "snapshot"))
    return True

def fix_bad_snapshots():
    """Remove category-page snapshots far below the product's other prices (subscription-tied prices
    stored by versions before 2026-12-01). Runs once."""
    if db.get_setting("fixed_snapshots_v1"): return 0
    c = db.conn(); n = 0
    for r in c.execute("SELECT product_id, date, price FROM points WHERE source='snapshot'").fetchall():
        med = c.execute("""SELECT price FROM points WHERE product_id=? AND source!='snapshot' ORDER BY price
                           LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM points WHERE product_id=? AND source!='snapshot')""",
                        (r["product_id"], r["product_id"])).fetchone()
        if med and r["price"] < med["price"] * 0.5:
            c.execute("DELETE FROM points WHERE product_id=? AND date=? AND source='snapshot'", (r["product_id"], r["date"]))
            c.execute("UPDATE products SET page_fetched_at=NULL WHERE id=?", (r["product_id"],)); n += 1
    c.commit(); db.set_setting("fixed_snapshots_v1", True)
    if n: assess_all()
    log.info("removed %d implausible snapshots", n); return n

def points(pid):
    return [dict(date=r["date"], price=r["price"], shopName=r["shop"], member=r["member"])
            for r in db.conn().execute("SELECT * FROM points WHERE product_id=? ORDER BY date", (pid,))]

# ---------------------------------------------------------------- free source: Prisjakt pages
_USED = re.compile(config.USED_WORDS, re.I)

def is_used(o):
    """Second-hand, refurbished, demo or opened: by the offer's condition, its shop, or words in its title."""
    return (o.get("condition") or "new") != "new" or bool(_USED.search(f"{o.get('shop') or ''} {o.get('name') or ''}"))

def in_stock(o):
    return (o.get("stock") or "").lower().replace("_", "") in ("instock", "limitedavailability")

def offer_counts(o, excluded):
    """An offer that may set the price we judge: new, priced, and from a shop that is not ignored."""
    return bool(o.get("price")) and o.get("shop") not in excluded and not is_used(o)

def set_units(pid=None):
    """Pack size (kg, litre, pieces, TB) read from product names, for prices per unit."""
    from . import units
    c = db.conn()
    rows = c.execute("SELECT p.id, p.name, c.name cat FROM products p LEFT JOIN categories c ON c.id=p.category_id"
                     + (" WHERE p.id=?" if pid else ""), (pid,) if pid else ()).fetchall()
    c.executemany("UPDATE products SET unit_qty=?, unit=? WHERE id=?",
                  [(*(units.unit_of(r["name"], r["cat"] or "") or (None, None)), r["id"]) for r in rows]); c.commit()

def read_product_page(pid):
    """Free: 3 months of history with shops, all current offers, name/image/category. Adds the product if new."""
    d = pjpages.product(pid)
    if not d["history"] and not d["offers"] and not d.get("name"): raise ValueError(f"Prisjakt has no data for product {pid}")
    _store_points(pid, d["history"], "page")
    f = dict(page_fetched_at=now(), url=f"{pjpages.BASE}/product.php?p={int(pid)}")
    excluded = db.shop_filter()
    new = [o for o in d["offers"] if offer_counts(o, excluded)]
    stocked = [o for o in new if in_stock(o)]
    if stocked:        # today's price: the cheapest new, in-stock offer from a shop that is not ignored
        best = min(stocked, key=lambda o: o["price"])
        db.conn().execute("INSERT OR IGNORE INTO points VALUES(?,?,?,?,?,?)",
                          (pid, now(), float(best["price"]), best["shop"], int(best["member"]), "offers"))
        f.update(lowest_price=best["price"])
    if new: f.update(offer_count=len(new), in_stock=int(bool(stocked)))
    c = db.conn()
    if not c.execute("SELECT name FROM products WHERE id=? AND name IS NOT NULL", (pid,)).fetchone():
        f.update(name=d["name"], image=d["image"])
    if d["category"]:
        cid, cname = d["category"]
        c.execute("INSERT OR IGNORE INTO categories(id, name, tracked) VALUES(?,?,0)", (cid, cname))
        if d.get("category_parents"):
            c.execute("UPDATE categories SET path=? WHERE id=? AND path IS NULL",
                      (json.dumps(d["category_parents"], ensure_ascii=False), cid))
        if not c.execute("SELECT category_id FROM products WHERE id=? AND category_id IS NOT NULL", (pid,)).fetchone():
            f["category_id"] = cid
    upsert_product(pid, **f)
    c.execute("INSERT OR REPLACE INTO offers_cache VALUES(?,?,?)", (pid, now(), json.dumps(d["offers"], ensure_ascii=False)))
    c.commit(); set_units(pid); return d

WORK = None    # {"total": requests planned, "done": requests made} while the nightly update runs; drives % and time left

def _tick():
    if WORK: WORK["done"] += 1

def plan_requests(cats):
    """Roughly how many page requests each category will need: its listing pages plus the product pages that are
    new or stale. A category never read before is assumed full (3 pages of 44, every product page new)."""
    c = db.conn(); full = config.PAGES_PER_CATEGORY * 44; out = {}
    for cat in cats:
        n, stale = c.execute("""SELECT COUNT(*), SUM(CASE WHEN page_fetched_at IS NULL OR page_fetched_at < ? THEN 1 ELSE 0 END)
                                FROM products WHERE category_id=?""", (ago(config.PAGE_REFRESH_DAYS), cat["id"])).fetchone()
        out[cat["id"]] = config.PAGES_PER_CATEGORY + ((stale or 0) + max(0, full - n) if n < full else (stale or 0))
    return out

def update_category(cat_id, pages=None, label=""):
    c = db.conn(); pages = pages or config.PAGES_PER_CATEGORY
    row = c.execute("SELECT * FROM categories WHERE id=?", (cat_id,)).fetchone()
    slug = row["slug"] if row and row["slug"] else pjpages.slug_for(cat_id)
    c.execute("UPDATE categories SET slug=? WHERE id=?", (slug, cat_id))
    seen, need_page, off = [], [], 0
    for page in range(pages):
        d = pjpages.category(slug, offset=off, cid=cat_id); _tick(); off += d["page_size"]
        if d.get("name"): c.execute("UPDATE categories SET name=? WHERE id=?", (d["name"], cat_id))
        if d.get("parents"): c.execute("UPDATE categories SET path=? WHERE id=?", (json.dumps(d["parents"], ensure_ascii=False), cat_id))
        for r in d["products"]:
            upsert_product(r["id"], name=r["name"], brand=r["brand"], category_id=cat_id, image=r["image"],
                           url=f"{pjpages.BASE}/product.php?p={r['id']}", rank_in_category=r["rank"],
                           rank_total=r["rank_total"], in_stock=None if r["in_stock"] is None else int(r["in_stock"]),
                           rating=r["rating"], rating_count=r["rating_count"], offer_count=r["offer_count"],
                           lowest_price=r["price"], last_seen=now())
            usable = add_snapshot(r["id"], r["price"]); seen.append(r["id"])
            p = c.execute("SELECT page_fetched_at FROM products WHERE id=?", (r["id"],)).fetchone()
            # read the product page when new, stale, or when its lowest price is set by an excluded shop
            if not p["page_fetched_at"] or p["page_fetched_at"] < ago(config.PAGE_REFRESH_DAYS) or not usable:
                need_page.append(r["id"])
        if not d["has_next"]: break
    c.commit()
    for i, pid in enumerate(need_page, 1):
        set_progress(f"{row['name'] if row else cat_id} · {i} of {len(need_page)}{label}")
        try: read_product_page(pid)
        except Exception as e: log.warning("product page %s: %s", pid, e)
        _tick()
    for pid in seen: assess_product(pid)
    c.execute("UPDATE categories SET last_refresh=? WHERE id=?", (now(), cat_id)); c.commit()
    return len(seen), len(need_page)

def update_all():
    """The free nightly job (also the 'Update now' button). Uses no credits."""
    t0 = now(); s = {"categories": 0, "products_seen": 0, "pages_read": 0, "errors": []}
    global WORK
    cats = db.conn().execute("SELECT id, name FROM categories WHERE tracked=1 ORDER BY name").fetchall()
    set_progress(f"Planning {len(cats)} categories")
    plan = plan_requests(cats); WORK = {"total": sum(plan.values()) or 1, "done": 0}; planned_done = 0
    try:
        for i, cat in enumerate(cats, 1):
            try:
                n, k = update_category(cat["id"], label=f" · category {i}/{len(cats)}")
                s["categories"] += 1; s["products_seen"] += n; s["pages_read"] += k
            except Exception as e:
                s["errors"].append(f"{cat['name']}: {str(e)[:120]}"); log.exception("category %s", cat["id"])
            planned_done += plan[cat["id"]]; WORK["done"] = planned_done   # re-sync when a category needed more or fewer pages than planned
    finally:
        WORK = None
    # watched products outside the tracked categories: read their page so their history keeps growing
    watched = [r["id"] for r in db.conn().execute(
        "SELECT p.id FROM products p LEFT JOIN categories c ON c.id=p.category_id WHERE p.id IN "
        "(SELECT product_id FROM list_items) AND (c.tracked IS NULL OR c.tracked=0 OR p.last_seen IS NULL OR p.last_seen < ?)",
        (ago(1),))]
    for i, pid in enumerate(watched, 1):
        set_progress(f"Watchlist: product {i} of {len(watched)}")
        try: read_product_page(pid); assess_product(pid); s["pages_read"] += 1
        except Exception as e: s["errors"].append(f"watch {pid}: {str(e)[:80]}")
    db.conn().commit(); set_progress("")
    try:
        from . import bundles; set_progress("Valuing bundles"); set_units(); bundles.refresh()
    except Exception as e: s["errors"].append(f"bundles: {str(e)[:80]}")
    try:
        from . import alerts; s["alerts"] = alerts.check_all()
    except Exception as e: s["errors"].append(f"alerts: {str(e)[:80]}")
    db.conn().execute("INSERT INTO runs VALUES(?,?,?)", (t0, now(), json.dumps(s, ensure_ascii=False))); db.conn().commit()
    log.info("update done: %s", s); return s

def tracked_ids():
    return [r[0] for r in db.conn().execute("SELECT DISTINCT product_id FROM list_items")]

def refresh_tracked():
    """Free: re-read the product page of everything in your lists, then check alerts. Runs every 3 hours."""
    from . import alerts
    recent = {r[0] for r in db.conn().execute("SELECT id FROM products WHERE page_fetched_at > ?", (ago(2 / 24),))}
    ids = [p for p in tracked_ids() if p not in recent]; errors = 0          # skip pages read in the last 2 hours
    for i, pid in enumerate(ids, 1):
        set_progress(f"Tracked products: {i} of {len(ids)}")
        try: read_product_page(pid); assess_product(pid)
        except Exception as e: errors += 1; log.warning("tracked %s: %s", pid, e)
    db.conn().commit(); set_progress("")
    return dict(tracked=len(ids), errors=errors, alerts=alerts.check_all())

# ---------------------------------------------------------------- optional paid source: ReefAPI full history
def full_history(pid):
    store_reef_history(pid, reef.call("price_history", product_id=int(pid), time_range="all")); assess_product(pid)
    db.conn().commit()

def search_remote(q): return reef.call("search", query=q).get("results") or []

def parse_product_ref(text):
    """A Prisjakt product link or number -> product id."""
    m = re.search(r"[?&]p=(\d+)", text) or re.fullmatch(r"\s*(\d{4,9})\s*", text)
    return int(m.group(1)) if m else None

# ---------------------------------------------------------------- scoring
def series(pid, excluded=None):
    excluded = db.shop_filter() if excluded is None else excluded
    return analysis.clean(analysis.to_daily(points(pid), price_div=1.0, exclude_shops=excluded))[0]

def assess_product(pid, excluded=None):
    excluded = db.shop_filter() if excluded is None else excluded
    pts = points(pid)
    s, n_bad = analysis.clean(analysis.to_daily(pts, price_div=1.0, exclude_shops=excluded))
    c = db.conn()
    if s.empty or s.dropna().empty:
        c.execute("DELETE FROM assessments WHERE product_id=?", (pid,)); return None
    a = analysis.assess(s)
    if (a.metrics.get("vs_ref") or 0) > 0.6:
        a.verdict = "CHECK"; a.score = 0
        a.reasons.insert(0, "Over 60% below its usual price: probably a price that needs a subscription, a "
                            "different product or an error. Check the shop before buying")
    if n_bad: a.reasons.append(f"Ignored {n_bad} day(s) of implausibly low prices (likely a mismatched offer)")
    kept = [p for p in pts if p["shopName"] not in excluded]
    member = bool(kept and kept[-1]["member"])
    if member: a.reasons.append("Current lowest price requires the shop's membership club")
    m = a.metrics; typical = m.get("typical"); ref = m.get("ref") or typical
    m["low"] = float(s.dropna().min())
    try: m["bw"] = analysis.buy_or_wait(s, a)
    except Exception: log.exception("buy_or_wait %s", pid)
    if a.verdict == "CHECK" and m.get("bw"): m["bw"]["advice"] = "CHECK"
    tail = s.dropna().iloc[-120:]
    m["spark"] = [round(float(v)) for v in tail.iloc[::max(1, len(tail) // 40)]] + [round(float(tail.iloc[-1]))]
    c.execute("INSERT OR REPLACE INTO assessments VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (pid, now(), a.price, a.verdict,
              a.score, a.confidence, m.get("vs_ref"), typical, (ref - a.price) if ref else None, m.get("days"),
              int(member), json.dumps(a.reasons, ensure_ascii=False), json.dumps(m, default=float)))
    return a

def assess_all():
    excluded = db.shop_filter()
    ids = [r["id"] for r in db.conn().execute("SELECT id FROM products")]
    for pid in ids:
        try: assess_product(pid, excluded)
        except Exception: log.exception("assess %s", pid)
    db.conn().commit()
    try:
        from . import bundles; bundles.refresh()      # versions compare stored prices: refresh them too
    except Exception: log.exception("bundles")
    return len(ids)

def resolve_category(text):
    """A Prisjakt category number or prisjakt.no/c/... link -> (id, name). Free."""
    text = text.strip()
    if text.isdigit(): return int(text), None
    k = re.search(r"(?:category\.php\?k=|--c)(\d+)", text)
    if k: return int(k.group(1)), None
    m = re.search(r"prisjakt\.no/c/([\w\-]+)", text)
    if not m: raise ValueError("Paste a category number or a prisjakt.no/c/... link")
    d = pjpages.category(m.group(1))
    if not d["category_id"]: raise ValueError("Could not find the category number on that page")
    return d["category_id"], d.get("name")
