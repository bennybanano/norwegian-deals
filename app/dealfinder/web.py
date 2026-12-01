import json, logging, os
from fastapi import FastAPI, Request, Form
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from . import config, db, ingest, reef, chart, scheduler
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
HERE = os.path.dirname(__file__)
app = FastAPI(title="Dealfinder")
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
T = Jinja2Templates(directory=os.path.join(HERE, "templates"))
RANK = {"EXCEPTIONAL": 5, "GOOD": 4, "FAIR-SALE": 3, "NORMAL": 2, "ABOVE-NORMAL": 1, "INSUFFICIENT": 0}
LABEL = {"EXCEPTIONAL": "Exceptional", "GOOD": "Good deal", "FAIR-SALE": "Ordinary sale", "NORMAL": "Normal price",
         "ABOVE-NORMAL": "Above normal", "INSUFFICIENT": "Too little history"}
T.env.filters["fromjson"] = json.loads
T.env.globals.update(LABEL=LABEL, kr=lambda v: "" if v is None else f"{v:,.0f} kr".replace(",", " "),
                     pct=lambda v: "" if v is None else (f"{v:.0%} under" if v >= 0.005 else f"{-v:.0%} over" if v <= -0.005 else "at typical"))

@app.on_event("startup")
def _start():
    db.init(); scheduler.start()

def ctx(request, **kw):
    c = db.conn()
    kw.update(request=request, credits_today=reef.used_today(), credits_month=reef.used_month(),
              cap_day=config.DAILY_CREDIT_CAP, cap_month=config.MONTHLY_CREDIT_CAP, refreshing=scheduler.running(),
              has_key=bool(config.REEF_KEY),
              categories=c.execute("SELECT id, name FROM categories WHERE tracked=1 ORDER BY name").fetchall())
    return kw

def rows(where="1=1", args=(), order="a.score DESC", limit=200):
    return db.conn().execute(f"""SELECT p.*, a.verdict, a.score, a.confidence, a.vs_ref, a.typical, a.saving, a.price AS cur,
        a.reasons, a.days, a.member, c.name AS cat FROM products p JOIN assessments a ON a.product_id=p.id
        LEFT JOIN categories c ON c.id=p.category_id WHERE {where} ORDER BY {order} LIMIT {int(limit)}""", args).fetchall()

@app.get("/")
def home(): return RedirectResponse("/deals")

@app.get("/healthz")
def health(): return {"ok": True}

@app.get("/deals", response_class=HTMLResponse)
def deals(request: Request, level: str = "GOOD", min_below: int = 0, confidence: str = "medium", category: int = 0,
          max_rank: int = 0, sort: str = "score"):
    w, a = ["a.verdict IN (%s)" % ",".join("?" * len([v for v, r in RANK.items() if r >= RANK.get(level, 4)]))], \
           [v for v, r in RANK.items() if r >= RANK.get(level, 4)]
    if min_below: w.append("a.vs_ref >= ?"); a.append(min_below / 100)
    if confidence == "high": w.append("a.confidence='high'")
    if confidence == "medium": w.append("a.confidence IN ('high','medium')")
    if category: w.append("p.category_id=?"); a.append(category)
    if max_rank: w.append("p.rank_in_category <= ?"); a.append(max_rank)
    order = {"score": "a.score DESC", "popular": "p.rank_in_category ASC", "saving": "a.saving DESC",
             "percent": "a.vs_ref DESC"}.get(sort, "a.score DESC")
    r = rows(" AND ".join(w), a, order)
    return T.TemplateResponse("deals.html", ctx(request, rows=r, f=dict(level=level, min_below=min_below,
                              confidence=confidence, category=category, max_rank=max_rank, sort=sort)))

@app.get("/popular", response_class=HTMLResponse)
def popular(request: Request, category: int = 0):
    if category: r = rows("p.category_id=?", (category,), "p.rank_in_category ASC", 100)
    else: r = rows("p.rank_in_category <= 5 AND p.category_id IN (SELECT id FROM categories WHERE tracked=1)", (),
                   "c.name, p.rank_in_category", 500)
    return T.TemplateResponse("popular.html", ctx(request, rows=r, category=category))

@app.get("/product/{pid}", response_class=HTMLResponse)
def product(request: Request, pid: int, msg: str = ""):
    c = db.conn(); p = c.execute("SELECT p.*, c.name AS cat FROM products p LEFT JOIN categories c ON c.id=p.category_id "
                                 "WHERE p.id=?", (pid,)).fetchone()
    if not p: return T.TemplateResponse("missing.html", ctx(request, pid=pid, msg=msg))
    a = c.execute("SELECT * FROM assessments WHERE product_id=?", (pid,)).fetchone()
    s = ingest.series(pid); m = json.loads(a["metrics"]) if a else {}
    svg = chart.svg(s, m.get("typical"), m.get("floor10"))
    off = c.execute("SELECT * FROM offers_cache WHERE product_id=?", (pid,)).fetchone()
    offers = json.loads(off["data"]).get("offers", []) if off else None
    excluded = set(db.get_setting("excluded_shops", []))
    return T.TemplateResponse("product.html", ctx(request, p=p, a=a, m=m, svg=svg, msg=msg,
        reasons=json.loads(a["reasons"]) if a else [], offers=offers, offers_at=off["fetched_at"] if off else None,
        excluded=excluded, low=float(s.min()) if not s.empty else None,
        hist_from=s.index[0].date() if not s.empty else None))

def _do(fn, back):
    try: fn(); return RedirectResponse(back, status_code=303)
    except (reef.BudgetExceeded, reef.ReefError, ValueError) as e:
        return RedirectResponse(f"{back}{'&' if '?' in back else '?'}msg={str(e)[:200]}", status_code=303)

@app.post("/product/{pid}/add")
def product_add(pid: int): return _do(lambda: ingest.lookup(pid), f"/product/{pid}")

@app.post("/product/{pid}/offers")
def product_offers(pid: int): return _do(lambda: ingest.offers(pid, max_age_h=0), f"/product/{pid}")

@app.post("/product/{pid}/history")
def product_history(pid: int):
    return _do(lambda: (ingest.fetch_history(pid), ingest.assess_product(pid), db.conn().commit()), f"/product/{pid}")

@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", remote: int = 0, msg: str = ""):
    local, found = [], None
    if q:
        like = f"%{q}%"
        local = db.conn().execute("""SELECT p.*, a.verdict, a.vs_ref, a.price AS cur, c.name AS cat FROM products p
            LEFT JOIN assessments a ON a.product_id=p.id LEFT JOIN categories c ON c.id=p.category_id
            WHERE p.name LIKE ? OR p.brand LIKE ? OR CAST(p.id AS TEXT)=? ORDER BY p.rank_in_category LIMIT 50""",
            (like, like, q)).fetchall()
        if remote:
            try: found = ingest.search_remote(q)
            except (reef.BudgetExceeded, reef.ReefError) as e: msg = str(e)
    return T.TemplateResponse("search.html", ctx(request, q=q, local=local, found=found, msg=msg))

@app.get("/settings", response_class=HTMLResponse)
def settings(request: Request, msg: str = ""):
    c = db.conn()
    cats = c.execute("""SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category_id=c.id) n FROM categories c
                        ORDER BY tracked DESC, name""").fetchall()
    runs = [dict(r) | {"summary": json.loads(r["summary"])} for r in
            c.execute("SELECT * FROM runs ORDER BY started DESC LIMIT 7")]
    days = c.execute("SELECT * FROM credits ORDER BY day DESC LIMIT 31").fetchall()
    stats = c.execute("SELECT (SELECT COUNT(*) FROM products) products, (SELECT COUNT(*) FROM points) points, "
                      "(SELECT COUNT(*) FROM products WHERE history_fetched_at IS NULL) waiting").fetchone()
    tracked = sum(1 for x in cats if x["tracked"])
    est = tracked * config.PAGES_PER_CATEGORY
    return T.TemplateResponse("settings.html", ctx(request, cats=cats, runs=runs, days=days, stats=stats, msg=msg,
        shops=", ".join(db.get_setting("excluded_shops", [])), est_nightly=est, pages=config.PAGES_PER_CATEGORY))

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
    return RedirectResponse("/settings?msg=" + ("Refresh started" if ok else "A refresh is already running"), status_code=303)
