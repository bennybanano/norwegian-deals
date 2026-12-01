import json, logging, os
from fastapi import FastAPI, Request, Form
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from . import config, db, ingest, reef, chart, scheduler, related
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
HERE = os.path.dirname(__file__)
app = FastAPI(title="Dealfinder")
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
T = Jinja2Templates(directory=os.path.join(HERE, "templates"))
RANK = {"EXCEPTIONAL": 5, "GOOD": 4, "FAIR-SALE": 3, "NORMAL": 2, "ABOVE-NORMAL": 1, "INSUFFICIENT": 0, "CHECK": 0}
LABEL = {"EXCEPTIONAL": "Exceptional", "GOOD": "Good deal", "FAIR-SALE": "Ordinary sale", "NORMAL": "Normal price",
         "ABOVE-NORMAL": "Above normal", "INSUFFICIENT": "New, little history", "CHECK": "Check price"}
HELP = {"EXCEPTIONAL": "Cheaper than at any time in its history (needs 6+ months of history)",
        "GOOD": "Rarely this cheap: in the cheapest few % of days, and well below its usual price",
        "FAIR-SALE": "Below its usual price, but it has been this cheap often: no rush",
        "NORMAL": "About what it usually costs", "ABOVE-NORMAL": "More expensive than usual: wait if you can",
        "INSUFFICIENT": "Not enough price history to judge yet",
        "CHECK": "Suspiciously cheap: usually a subscription price, another product or an error"}
ICON = {"EXCEPTIONAL": "★", "GOOD": "✓", "FAIR-SALE": "%", "NORMAL": "–", "ABOVE-NORMAL": "▲", "INSUFFICIENT": "?", "CHECK": "!"}
def _num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)
def kr(v): return f"{v:,.0f} kr".replace(",", " ") if _num(v) else "–"
def tone(v):
    """Colour class for a 'share under typical' value."""
    if not _num(v): return "t-none"
    return "t-great" if v >= 0.15 else "t-good" if v >= 0.05 else "t-flat" if v > -0.03 else "t-bad"
def badge(v):
    if not _num(v): return ""
    return f"−{v:.0%}" if v >= 0.005 else (f"+{-v:.0%}" if v <= -0.005 else "±0%")
T.env.filters["fromjson"] = json.loads
T.env.filters["stock"] = lambda v: {"InStock": "In stock", "OutOfStock": "Out of stock", "Backorder": "Backorder",
    "PreOrder": "Pre-order", "LimitedAvailability": "Few left", "SoldOut": "Sold out"}.get(v or "", (v or "").replace("_", " "))
T.env.globals.update(LABEL=LABEL, ICON=ICON, HELP=HELP, kr=kr, tone=tone, badge=badge, spark=chart.spark)

@app.on_event("startup")
def _start():
    db.init(); ingest.fix_bad_snapshots(); scheduler.start()

def ctx(request, **kw):
    c = db.conn()
    pr = c.execute("SELECT text FROM progress WHERE id=1").fetchone()
    kw.update(request=request, credits_month=reef.used_month(), refreshing=scheduler.running(),
              progress=pr["text"] if pr and scheduler.running() else "", has_key=bool(config.REEF_KEY),
              categories=c.execute("""SELECT DISTINCT c.id, c.name FROM categories c JOIN products p ON p.category_id=c.id
                                      WHERE c.name IS NOT NULL ORDER BY c.name""").fetchall(),
              watch_count=c.execute("SELECT COUNT(*) FROM products WHERE watch=1").fetchone()[0])
    return kw

SORTS = {"score": ("Best deal", "a.score DESC"), "percent": ("Biggest discount (%)", "a.vs_ref DESC"),
         "saving": ("Biggest saving (kr)", "a.saving DESC"), "popular": ("Most popular", "COALESCE(p.rank_total, 999999)"),
         "cat_popular": ("Most popular in its category", "COALESCE(p.rank_in_category, 999)"),
         "cheap": ("Cheapest first", "a.price ASC"), "expensive": ("Most expensive first", "a.price DESC"),
         "rating": ("Best rated", "COALESCE(p.rating, 0) DESC"), "fresh": ("Newest price drop", "json_extract(a.metrics,'$.current_run_days') ASC")}

def browse(level="", min_below=0, confidence="", category=0, brand="", price_min=0, price_max=0, top=0,
           in_stock=0, watch=0, q="", sort="score", advice="", limit=300):
    """Shared filtered product list for every page."""
    w, a = ["1=1"], []
    if level in RANK:
        ok = [v for v, r in RANK.items() if r >= RANK[level] and r > 0]
        w.append(f"a.verdict IN ({','.join('?' * len(ok))})"); a += ok
    if min_below: w.append("a.vs_ref >= ?"); a.append(min_below / 100)
    if confidence == "high": w.append("a.confidence='high'")
    if confidence == "medium": w.append("a.confidence IN ('high','medium')")
    if category: w.append("p.category_id=?"); a.append(category)
    if brand: w.append("(p.brand LIKE ? OR p.name LIKE ?)"); a += [f"{brand}%", f"{brand}%"]
    if q: w.append("(p.name LIKE ? OR p.brand LIKE ?)"); a += [f"%{q}%", f"%{q}%"]
    if price_min: w.append("a.price >= ?"); a.append(price_min)
    if price_max: w.append("a.price <= ?"); a.append(price_max)
    if top: w.append("p.rank_in_category <= ?"); a.append(top)
    if in_stock: w.append("COALESCE(p.in_stock, 1)=1")
    if watch: w.append("p.watch=1")
    if advice == "BUY": w.append("json_extract(a.metrics,'$.bw.advice')='BUY'")
    if advice == "NOWAIT": w.append("COALESCE(json_extract(a.metrics,'$.bw.advice'),'')!='WAIT'")
    order = SORTS.get(sort, SORTS["score"])[1]
    c = db.conn()
    total = c.execute(f"SELECT COUNT(*) FROM products p JOIN assessments a ON a.product_id=p.id WHERE {' AND '.join(w)}", a).fetchone()[0]
    rows = c.execute(f"""SELECT p.*, a.verdict, a.score, a.confidence, a.vs_ref, a.typical, a.saving, a.price AS cur,
        a.reasons, a.days, a.member, a.metrics, c.name AS cat FROM products p JOIN assessments a ON a.product_id=p.id
        LEFT JOIN categories c ON c.id=p.category_id WHERE {' AND '.join(w)} ORDER BY {order}, p.id LIMIT {int(limit)}""", a).fetchall()
    return [dict(r) | {"m": json.loads(r["metrics"] or "{}")} for r in rows], total

def page(request, template, title, defaults, **f):
    f = {k: (v if v not in (None, "") else defaults.get(k, v)) for k, v in f.items()}
    rows, total = browse(**{k: v for k, v in f.items() if k != "limit"}, limit=f.get("limit") or 300)
    brands = db.conn().execute("""SELECT brand, COUNT(*) n FROM products WHERE brand IS NOT NULL AND brand != ''
                                  GROUP BY brand HAVING n >= 3 ORDER BY brand""").fetchall()
    return T.TemplateResponse(template, ctx(request, rows=rows, total=total, f=f, title=title, sorts=SORTS,
                                            brands=brands, unverified=[r["id"] for r in rows if not r["history_fetched_at"]][:30]))

@app.get("/")
def home(): return RedirectResponse("/deals")

@app.get("/healthz")
def health(): return {"ok": True}

@app.get("/deals", response_class=HTMLResponse)
def deals(request: Request, level: str = "GOOD", min_below: int = 0, confidence: str = "", category: int = 0,
          brand: str = "", price_min: int = 0, price_max: int = 0, top: int = 0, in_stock: int = 1, q: str = "",
          sort: str = "score", advice: str = ""):
    return page(request, "list.html", "Deals worth buying", {}, level=level, min_below=min_below, confidence=confidence,
                category=category, brand=brand, price_min=price_min, price_max=price_max, top=top, in_stock=in_stock,
                q=q, sort=sort, advice=advice)

@app.get("/popular", response_class=HTMLResponse)
def popular(request: Request, level: str = "", min_below: int = 0, confidence: str = "", category: int = 0,
            brand: str = "", price_min: int = 0, price_max: int = 0, top: int = 0, in_stock: int = 0, q: str = "",
            sort: str = "popular", advice: str = ""):
    return page(request, "list.html", "Most popular", {}, level=level, min_below=min_below, confidence=confidence,
                category=category, brand=brand, price_min=price_min, price_max=price_max, top=top, in_stock=in_stock,
                q=q, sort=sort, advice=advice, limit=150)

@app.get("/watchlist", response_class=HTMLResponse)
def watchlist(request: Request, sort: str = "score"):
    return page(request, "list.html", "Watchlist", {}, watch=1, sort=sort)

@app.get("/product/{pid}", response_class=HTMLResponse)
def product(request: Request, pid: int, msg: str = ""):
    c = db.conn(); q = "SELECT p.*, c.name AS cat FROM products p LEFT JOIN categories c ON c.id=p.category_id WHERE p.id=?"
    p = c.execute(q, (pid,)).fetchone()
    if not p: return T.TemplateResponse("missing.html", ctx(request, pid=pid, msg=msg))
    if not p["page_fetched_at"] or p["page_fetched_at"] < ingest.ago(0.25):
        try: ingest.read_product_page(pid); ingest.assess_product(pid); c.commit(); p = c.execute(q, (pid,)).fetchone()
        except Exception as e: msg = msg or f"Could not refresh from Prisjakt: {str(e)[:120]}"
    a = c.execute("SELECT * FROM assessments WHERE product_id=?", (pid,)).fetchone()
    s = ingest.series(pid); m = json.loads(a["metrics"]) if a else {}
    off = c.execute("SELECT * FROM offers_cache WHERE product_id=?", (pid,)).fetchone()
    versions = []
    if p["category_id"]:
        for r in c.execute("""SELECT p.id, p.name, p.image, a.price, a.verdict, a.vs_ref FROM products p
                              JOIN assessments a ON a.product_id=p.id WHERE p.category_id=? AND p.id != ?""", (p["category_id"], pid)):
            if related.same_model(p["name"], r["name"]): versions.append(dict(r))
        versions.sort(key=lambda r: r["price"] or 1e12)
    return T.TemplateResponse("product.html", ctx(request, p=p, a=a, m=m, msg=msg,
        svg=chart.svg(s, m.get("typical"), m.get("floor10")), reasons=json.loads(a["reasons"]) if a else [],
        offers=json.loads(off["data"]) if off else None, offers_at=off["fetched_at"] if off else None,
        excluded=set(db.get_setting("excluded_shops", [])), low=float(s.min()) if not s.empty else None,
        hist_from=s.index[0].date() if not s.empty else None, versions=versions))

def _do(fn, back):
    try: fn(); return RedirectResponse(back, status_code=303)
    except (reef.BudgetExceeded, reef.ReefError, ValueError) as e:
        return RedirectResponse(f"{back}{'&' if '?' in back else '?'}msg={str(e)[:200]}", status_code=303)

def _add(pid):
    ingest.read_product_page(pid); ingest.upsert_product(pid, watch=1); ingest.assess_product(pid); db.conn().commit()

@app.post("/product/{pid}/add")
def product_add(pid: int): return _do(lambda: _add(pid), f"/product/{pid}")

@app.post("/product/{pid}/watch")
def product_watch(pid: int):
    db.conn().execute("UPDATE products SET watch = 1 - COALESCE(watch, 0) WHERE id=?", (pid,)); db.conn().commit()
    return RedirectResponse(f"/product/{pid}", status_code=303)

@app.post("/product/{pid}/history")
def product_history(pid: int): return _do(lambda: ingest.full_history(pid), f"/product/{pid}")

@app.post("/deals/verify")
def deals_verify(ids: str = Form(""), back: str = Form("/deals")):
    def go():
        for pid in [int(x) for x in ids.split(",") if x.strip().isdigit()]: ingest.full_history(pid)
    return _do(go, back if back.startswith("/") else "/deals")

@app.post("/lookup")
def lookup(text: str = Form(...)):
    pid = ingest.parse_product_ref(text)
    if not pid: return RedirectResponse("/search?msg=Paste a prisjakt.no product link or product number", status_code=303)
    return _do(lambda: _add(pid), f"/product/{pid}")

@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", remote: int = 0, msg: str = "", sort: str = "popular"):
    found = None
    if q and remote and config.REEF_KEY:
        try: found = ingest.search_remote(q)
        except (reef.BudgetExceeded, reef.ReefError) as e: msg = str(e)
    rows, total = browse(q=q, sort=sort, limit=100) if q else ([], 0)
    return T.TemplateResponse("search.html", ctx(request, q=q, rows=rows, total=total, found=found, msg=msg))

@app.get("/settings", response_class=HTMLResponse)
def settings(request: Request, msg: str = ""):
    c = db.conn()
    cats = c.execute("""SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category_id=c.id) n FROM categories c
                        ORDER BY tracked DESC, name""").fetchall()
    runs = [dict(r) | {"summary": json.loads(r["summary"])} for r in c.execute("SELECT * FROM runs ORDER BY started DESC LIMIT 7")]
    days = c.execute("SELECT * FROM credits ORDER BY day DESC LIMIT 31").fetchall()
    stats = c.execute("SELECT (SELECT COUNT(*) FROM products) products, (SELECT COUNT(*) FROM points) points, "
                      "(SELECT COUNT(*) FROM products WHERE history_fetched_at IS NOT NULL) deep").fetchone()
    return T.TemplateResponse("settings.html", ctx(request, cats=cats, runs=runs, days=days, stats=stats, msg=msg,
        shops=", ".join(db.get_setting("excluded_shops", [])), pages=config.PAGES_PER_CATEGORY,
        hour=config.REFRESH_HOUR, scheduler_on=config.SCHEDULER))

@app.post("/settings/categories/add")
def cat_add(text: str = Form(...)):
    def go():
        cid, name = ingest.resolve_category(text)
        db.conn().execute("INSERT INTO categories(id, name, tracked) VALUES(?,?,1) ON CONFLICT(id) DO UPDATE SET tracked=1",
                          (cid, name)); db.conn().commit()
    return _do(go, "/settings")

@app.post("/settings/categories/{cid}/toggle")
def cat_toggle(cid: int):
    db.conn().execute("UPDATE categories SET tracked=1-tracked WHERE id=?", (cid,)); db.conn().commit()
    return RedirectResponse("/settings", status_code=303)

@app.post("/settings/shops")
def shops(text: str = Form("")):
    db.set_setting("excluded_shops", [s.strip() for s in text.split(",") if s.strip()]); ingest.assess_all()
    return RedirectResponse("/settings?msg=Shop list saved and all products re-scored", status_code=303)

@app.post("/settings/refresh")
def refresh():
    ok = scheduler.run_now()
    return RedirectResponse("/settings?msg=" + ("Update started: it runs in the background, progress shows at the top"
                            if ok else "An update is already running"), status_code=303)

@app.post("/category/{cid}/update")
def category_update(cid: int, back: str = Form("/popular")):
    scheduler.run_now(lambda: (ingest.update_category(cid), ingest.set_progress("")))
    return RedirectResponse(back if back.startswith("/") else "/popular", status_code=303)
