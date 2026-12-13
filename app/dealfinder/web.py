import json, logging, os, re
from urllib.parse import quote
from fastapi import FastAPI, Request, Form
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from . import config, db, ingest, reef, chart, scheduler, related, alerts, bundles, importer, pjpages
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
T.env.globals.update(is_used=lambda o: ingest.is_used(o), in_stock=lambda o: ingest.in_stock(o))
def unitp(price, qty, unit):
    from . import units
    u = units.per_unit(price, qty, unit)
    if not u: return ""
    v, lab = u; return (f"{v:,.2f}" if v < 10 else f"{v:,.0f}").replace(",", " ").replace(".", ",") + " " + lab
def unit_name(name, cat=""):
    from . import units; return units.unit_of(name, cat) or (None, None)
T.env.globals.update(unitp=unitp, unit_name=unit_name)
from datetime import datetime as _dt
def _when(v):
    """'2026-12-01T20:10:33' (UTC) -> '1 Dec 21:10'"""
    try:                                   # stored times are UTC; show them in local (Oslo) time
        from datetime import timezone as _tz; from zoneinfo import ZoneInfo as _Z
        d = _dt.fromisoformat(str(v)[:19]).replace(tzinfo=_tz.utc).astimezone(_Z(config.TZ)); return f"{d.day} {d.strftime('%b')} {d:%H:%M}"
    except Exception: return ""
T.env.filters["when"] = _when
T.env.filters["stock"] = lambda v: {"InStock": "In stock", "OutOfStock": "Out of stock", "Backorder": "Backorder",
    "PreOrder": "Pre-order", "LimitedAvailability": "Few left", "SoldOut": "Sold out"}.get(v or "", (v or "").replace("_", " "))
SIGNALS = {  # one clear signal per product: (label, one-line meaning)
    "check": ("Check price", "Suspiciously cheap: often a subscription price or another product"),
    "wait": ("Wait", "Likely cheaper within weeks"),
    "best": ("Lowest ever", "Cheaper than at any point in its history"),
    "good": ("Good price", "Rarely this cheap"),
    "sale": ("Routine sale", "On sale, but it's this cheap often"),
    "high": ("Above usual", "Costs more than it usually does"),
    "new": ("New", "Too little history to judge yet"),
    "normal": ("Usual price", "About what it normally costs"),
}
def signal(verdict, m):
    adv = ((m or {}).get("bw") or {}).get("advice")
    key = ("check" if verdict == "CHECK" else "wait" if adv == "WAIT" else "best" if verdict == "EXCEPTIONAL"
           else "good" if verdict == "GOOD" or adv == "BUY" else "sale" if verdict == "FAIR-SALE"
           else "high" if verdict == "ABOVE-NORMAL" else "new" if verdict == "INSUFFICIENT" else "normal")
    return dict(key=key, label=SIGNALS[key][0], hint=SIGNALS[key][1])
def note(r):
    """The single most useful extra fact for a list card: (icon, short text, style) or None."""
    m = r.get("m") or {}; bw = m.get("bw") or {}
    if r.get("in_stock") == 0: return ("info", "Out of stock", "bad")
    if r.get("best_value") and r.get("extra_value"): return ("bolt", "Best value", "good")
    if r.get("member"): return ("star", "Member", "")
    if m.get("pct_cheaper_days") == 0 and m.get("days"): return ("down", f"Lowest in {m['days']}d", "good")
    if bw.get("advice") == "WAIT" and bw.get("sale_price"): return ("clock", f"Often {kr(bw['sale_price'])}", "")
    if bw.get("sales_per_year", 0) >= 3 and bw.get("on_sale"): return ("clock", f"{bw['sales_per_year']:.0f}× a year", "")
    if (m.get("drift_90") or 0) < -0.04: return ("down", f"Falling {-m['drift_90']:.0%}", "")
    return None
def short_name(name, versions):
    """A version's name without the words it shares with the family's base product."""
    base = min((v["name"] for v in versions), key=len, default=None)
    if not base or name == base: return name
    out = name
    for word in base.split():
        out = __import__("re").sub(r"(?i)(?<!\w)" + __import__("re").escape(word) + r"(?!\w)", "", out, count=1)
    out = __import__("re").sub(r"^[\s\-–:]+|\s{2,}", lambda m: "" if m.start() == 0 else " ", out).strip()
    return out or name

def qs(request, **change):
    """Current URL with some query parameters changed (None removes one)."""
    from urllib.parse import urlencode
    q = dict(request.query_params); q.pop("msg", None)
    for k, v in change.items():
        if v in (None, "", 0): q.pop(k, None)
        else: q[k] = v
    return request.url.path + ("?" + urlencode(q) if q else "")
def mode_of(request):
    m = request.query_params.get("mode") or db.get_setting("mode") or "auto"
    return m if m in ("auto", "light", "dark") else "auto"
T.env.globals.update(LABEL=LABEL, ICON=ICON, HELP=HELP, kr=kr, tone=tone, badge=badge, spark=chart.spark,
                     signal=signal, note=note, SIGNALS=SIGNALS, qs=qs, short_name=short_name)

@app.middleware("http")
async def drop_empty_params(request: Request, call_next):
    """Forms send empty fields (price_min=); treat them as not set instead of rejecting the request."""
    from urllib.parse import parse_qsl, urlencode
    qs_ = request.scope.get("query_string", b"").decode()
    if qs_:
        kept = [(k, v) for k, v in parse_qsl(qs_, keep_blank_values=True) if v != ""]
        request.scope["query_string"] = urlencode(kept).encode()
    return await call_next(request)

@app.post("/settings/mode")
def set_mode(mode: str = Form("auto")):
    if mode in ("auto", "light", "dark"): db.set_setting("mode", mode)
    return RedirectResponse("/settings#look", status_code=303)

@app.on_event("startup")
def _start():
    db.init()
    ingest.set_progress(""); ingest.fix_bad_snapshots(); ingest.set_units(); scheduler.start()   # clear text left by a job cut off by a restart
    if db.get_setting("rescore_needed"):              # shop list changed by an update: re-score in the background
        db.set_setting("rescore_needed", 0); scheduler.queue(ingest.assess_all)

def progress_state():
    """What the background job is doing, and how far along it is (0-1, or None when unknown)."""
    import re as _re
    pr = db.conn().execute("SELECT text FROM progress WHERE id=1").fetchone()
    ptxt = pr["text"] if pr and scheduler.running() else ""
    pct = None
    if ptxt and ingest.WORK:                     # nightly update: share of planned page requests done
        return ptxt, min(0.99, ingest.WORK["done"] / ingest.WORK["total"])
    if ptxt:
        mc, mp = _re.search(r"(\d+)/(\d+)", ptxt), _re.search(r"(\d+) of (\d+)", ptxt)
        if mc: pct = ((int(mc[1]) - 1) + (int(mp[1]) / int(mp[2]) if mp else 0)) / int(mc[2])
        elif mp: pct = int(mp[1]) / int(mp[2])
    return ptxt, pct

@app.get("/progress")
def progress_json():
    ptxt, pct = progress_state()
    return {"running": scheduler.running(), "text": ptxt, "pct": pct, "left": time_left(pct)}

def time_left(pct):
    """Seconds left, from how long the job has taken so far. None until there is enough to go on."""
    import time as _t
    t0 = scheduler.started
    if pct is None or t0 is None or pct < 0.03: return None
    spent = _t.time() - t0
    return round(spent * (1 - pct) / pct) if spent >= 15 else None

def ctx(request, **kw):
    c = db.conn()
    ptxt, pct = progress_state()
    kw.update(request=request, credits_month=reef.used_month(), refreshing=scheduler.running(), mode=mode_of(request),
              progress=ptxt, progress_pct=pct, has_key=bool(config.REEF_KEY),
              categories=c.execute("""SELECT DISTINCT c.id, c.name FROM categories c JOIN products p ON p.category_id=c.id
                                      WHERE c.name IS NOT NULL ORDER BY c.name""").fetchall(),
              all_lists=c.execute("SELECT id, name FROM lists ORDER BY id").fetchall(),
              watch_count=c.execute("SELECT COUNT(DISTINCT product_id) FROM list_items").fetchone()[0],
              lists=c.execute("SELECT id, name FROM lists ORDER BY id").fetchall())
    return kw

SORTS = {"score": ("Best deal", "a.score DESC"), "percent": ("Biggest discount (%)", "a.vs_ref DESC"),
         "saving": ("Biggest saving (kr)", "a.saving DESC"), "popular": ("Most popular", "COALESCE(p.rank_total, 999999)"),
         "cat_popular": ("Most popular in its category", "COALESCE(p.rank_in_category, 999)"),
         "cheap": ("Cheapest first", "a.price ASC"), "expensive": ("Most expensive first", "a.price DESC"),
         "value": ("Best value (bundles counted)", "COALESCE(p.effective_price, a.price) ASC"),
         "unit": ("Lowest unit price (kg, L, pcs, TB)", "p.unit_qty IS NULL, a.price / p.unit_qty ASC"),
         "rating": ("Best rated", "COALESCE(p.rating, 0) DESC"), "fresh": ("Newest price drop", "json_extract(a.metrics,'$.current_run_days') ASC")}

ACCESSORY_WORDS = [" til ", " for ", "deksel", "etui", "cover", "case", "skjermbeskytt", "reservedel", "lader", "kabel",
                   "holder", "stropp", "reim", "veske", "beskytt"]

def browse(level="", min_below=0, confidence="", category=0, brand="", price_min=0, price_max=0, top=0,
           in_stock=0, watch=0, q="", sort="score", advice="", list_id=0, new_days=0, limit=300):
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
    for t in re.findall(r"[\w.+-]+", q or ""):           # every word must match, in any order
        w.append("(p.name LIKE ? OR p.brand LIKE ?)"); a += [f"%{t}%", f"%{t}%"]
    if price_min: w.append("a.price >= ?"); a.append(price_min)
    if price_max: w.append("a.price <= ?"); a.append(price_max)
    if top: w.append("p.rank_in_category <= ?"); a.append(top)
    if in_stock: w.append("COALESCE(p.in_stock, 1)=1")
    if watch: w.append("p.id IN (SELECT product_id FROM list_items)")
    if list_id: w.append("p.id IN (SELECT product_id FROM list_items WHERE list_id=?)"); a.append(list_id)
    if new_days: w.append("json_extract(a.metrics,'$.current_run_days') <= ?"); a.append(new_days)
    if advice == "BUY": w.append("json_extract(a.metrics,'$.bw.advice')='BUY'")
    if advice == "NOWAIT": w.append("COALESCE(json_extract(a.metrics,'$.bw.advice'),'')!='WAIT'")
    order = SORTS.get(sort, SORTS["score"])[1]
    if sort == "relevance" and q:
        lit = lambda x: "'" + x.replace("'", "''") + "'"
        acc = [w for w in ACCESSORY_WORDS if w.strip() not in q.lower()]
        demote = " OR ".join(f"lower(p.name) LIKE {lit('%' + w + '%')}" for w in acc) or "0"
        order = (f"(lower(p.name) LIKE {lit('%' + q.lower().strip() + '%')}) DESC, ({demote}) ASC, "
                 "COALESCE(p.rank_total, 999999)")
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

def tree():
    """Category tree built from each tracked category's path on Prisjakt (top > middle > category)."""
    c = db.conn(); nodes = {}; leaves = []
    stats = {r["category_id"]: dict(r) for r in c.execute("""SELECT p.category_id, COUNT(*) n,
        SUM(a.verdict IN ('GOOD','EXCEPTIONAL')) deals FROM products p JOIN assessments a ON a.product_id=p.id GROUP BY 1""")}
    for cat in c.execute("SELECT * FROM categories WHERE tracked=1 OR id IN (SELECT category_id FROM products p JOIN list_items li ON li.product_id=p.id)"):
        st = stats.get(cat["id"])
        if not st: continue
        path = json.loads(cat["path"] or "[]") or [dict(id=-1, name="Other")]
        img = c.execute("""SELECT image FROM products WHERE category_id=? AND image IS NOT NULL
                           ORDER BY COALESCE(rank_in_category, 999) LIMIT 1""", (cat["id"],)).fetchone()
        leaf = dict(id=cat["id"], name=cat["name"], n=st["n"], deals=st["deals"] or 0, image=img["image"] if img else None,
                    path=path, leaf=True)
        leaves.append(leaf)
        for depth, node in enumerate(path):
            nd = nodes.setdefault(node["id"], dict(id=node["id"], name=node["name"], depth=depth,
                                                  parent=path[depth - 1]["id"] if depth else None, n=0, deals=0, images=[], leaf=False))
            nd["n"] += st["n"]; nd["deals"] += st["deals"] or 0
            if img and len(nd["images"]) < 4: nd["images"].append(img["image"])
    return nodes, leaves

def children(node_id):
    nodes, leaves = tree()
    if node_id is None:
        return sorted([n for n in nodes.values() if n["depth"] == 0], key=lambda n: n["name"]), nodes
    kids = [n for n in nodes.values() if n["parent"] == node_id]
    kids += [l for l in leaves if l["path"] and l["path"][-1]["id"] == node_id]
    return sorted(kids, key=lambda n: (-n["n"])), nodes

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    rails = [
        ("New today", "/deals?sort=score&level=GOOD", browse(level="GOOD", new_days=1, in_stock=1, limit=12)[0]),
        ("Rare low prices", "/deals?advice=BUY", browse(advice="BUY", in_stock=1, limit=12)[0]),
        ("Biggest drops", "/deals?level=FAIR-SALE&sort=percent", browse(level="FAIR-SALE", sort="percent", in_stock=1, limit=12)[0]),
        ("Most popular", "/popular", browse(sort="popular", limit=12)[0]),
        ("Your lists", "/mine", browse(watch=1, sort="score", limit=12)[0]),
    ]
    tops, _ = children(None)
    return T.TemplateResponse("home.html", ctx(request, rails=[r for r in rails if r[2]], tops=tops))

def catindex():
    """All of Prisjakt's categories as {id: node}, refreshed weekly from one page. None until first loaded."""
    c = db.conn(); t = db.get_setting("catindex_at")
    if not t or t < ingest.ago(7):
        try:
            rows = pjpages.category_index()
            if len(rows) > 200:
                c.execute("DELETE FROM catindex")
                c.executemany("INSERT INTO catindex VALUES(?,?,?)", [(r["id"], r["name"], r["parent"]) for r in rows])
                db.set_setting("catindex_at", ingest.now()); c.commit()
        except Exception: logging.getLogger("dealfinder").exception("category index")
    nodes = {r["id"]: dict(r) | {"kids": []} for r in c.execute("SELECT * FROM catindex")}
    if not nodes: return None
    for n in nodes.values():
        if n["parent"] in nodes: nodes[n["parent"]]["kids"].append(n["id"])
    stack = [i for i, n in nodes.items() if n["parent"] is None and n["name"].endswith(" Beta")]   # English duplicates
    while stack:
        i = stack.pop(); stack += nodes[i]["kids"]; nodes.pop(i)
    for n in nodes.values(): n["kids"] = [k for k in n["kids"] if k in nodes]
    tracked = {r[0] for r in c.execute("SELECT id FROM categories WHERE tracked=1")}
    def walk(i):
        n = nodes[i]
        if "ntr" not in n: n["tracked"] = i in tracked; n["ntr"] = n["tracked"] + sum(walk(k) for k in n["kids"])
        return n["ntr"]
    for i in list(nodes): walk(i)
    return nodes

def peek(cid):
    """The first page of an untracked category, live from Prisjakt (cached 12 h), with our verdicts where known."""
    c = db.conn(); r = c.execute("SELECT * FROM catpeek WHERE id=?", (cid,)).fetchone()
    if r and r["fetched"] > ingest.ago(0.5): d = json.loads(r["data"])
    else:
        d = pjpages.category(cid=cid)
        c.execute("INSERT OR REPLACE INTO catpeek VALUES(?,?,?)", (cid, ingest.now(), json.dumps(d, ensure_ascii=False))); c.commit()
    known = {a["product_id"]: a for a in c.execute(
        f"SELECT * FROM assessments WHERE product_id IN ({','.join('?' * len(d['products']))})", [p["id"] for p in d["products"]])}
    for p in d["products"]:
        a = known.get(p["id"]); p["verdict"] = a["verdict"] if a else None; p["m"] = json.loads(a["metrics"]) if a else {}
    return d

@app.get("/categories", response_class=HTMLResponse)
def categories(request: Request):
    tops, _ = children(None); idx = catindex()
    depts = sorted([n for n in idx.values() if n["parent"] is None and n["kids"]], key=lambda n: n["name"]) if idx else []
    allcats = [[n["id"], n["name"], idx[n["parent"]]["name"] if n["parent"] in idx else ""] for n in idx.values()] if idx else []
    return T.TemplateResponse("categories.html", ctx(request, node=None, kids=tops, crumbs=[], depts=depts,
                              allcats=sorted(allcats, key=lambda x: x[1].lower())))

@app.get("/categories/{nid}", response_class=HTMLResponse)
def category_node(request: Request, nid: int):
    idx = catindex() or {}; live, err = None, ""
    try: live = peek(nid)
    except Exception as e: err = f"Could not reach Prisjakt: {str(e)[:100]}"
    if live or nid in idx:
        me = idx.get(nid) or {}
        tracked = {r[0] for r in db.conn().execute("SELECT id FROM categories WHERE tracked=1")}
        node = dict(id=nid, name=me.get("name") or (live or {}).get("name") or f"Category {nid}", tracked=nid in tracked)
        if live and live.get("parents"): crumbs = live["parents"]
        else:
            crumbs, cur = [], me
            while cur.get("parent") in idx: cur = idx[cur["parent"]]; crumbs.insert(0, cur)
        def kid(i, name, logo=None):
            n = idx.get(i) or {}
            return dict(id=i, name=n.get("name") or name, logo=logo, tracked=i in tracked,
                        ntr=n.get("ntr", int(i in tracked)), kids=n.get("kids", []))
        subs = [kid(k["id"], k["name"], k.get("logo")) for k in (live or {}).get("children", []) if k["id"] != nid]
        have = {k["id"] for k in subs}
        subs += sorted((kid(k, idx[k]["name"]) for k in me.get("kids", []) if k not in have), key=lambda n: n["name"].lower())
        return T.TemplateResponse("catnode.html", ctx(request, node=node, crumbs=crumbs, subs=subs, live=live, err=err,
                                  title=node["name"]))
    kids, nodes = children(nid)
    if nid not in nodes: return RedirectResponse("/categories")
    crumbs, cur = [], nodes[nid]
    while cur["parent"] is not None: cur = nodes[cur["parent"]]; crumbs.insert(0, cur)
    return T.TemplateResponse("categories.html", ctx(request, node=nodes[nid], kids=kids, crumbs=crumbs))

@app.get("/c/{cid}", response_class=HTMLResponse)
def category_page(request: Request, cid: int, level: str = "", min_below: int = 0, confidence: str = "", brand: str = "",
                  price_min: int = 0, price_max: int = 0, top: int = 0, in_stock: int = 0, q: str = "",
                  sort: str = "cat_popular", advice: str = ""):
    c = db.conn(); cat = c.execute("SELECT * FROM categories WHERE id=?", (cid,)).fetchone()
    if not cat: return RedirectResponse("/categories")
    f = dict(level=level, min_below=min_below, confidence=confidence, category=cid, brand=brand, price_min=price_min,
             price_max=price_max, top=top, in_stock=in_stock, q=q, sort=sort, advice=advice)
    rows, total = browse(**f, limit=300)
    deals = c.execute("""SELECT COUNT(*) FROM products p JOIN assessments a ON a.product_id=p.id
                         WHERE p.category_id=? AND a.verdict IN ('GOOD','EXCEPTIONAL')""", (cid,)).fetchone()[0]
    brands = c.execute("""SELECT brand, COUNT(*) n FROM products WHERE category_id=? AND brand IS NOT NULL AND brand != ''
                          GROUP BY brand ORDER BY n DESC LIMIT 12""", (cid,)).fetchall()
    return T.TemplateResponse("category.html", ctx(request, cat=cat, path=json.loads(cat["path"] or "[]"), rows=rows,
                              total=total, f=f, sorts=SORTS, brands=brands, deals=deals, title=cat["name"]))

@app.get("/healthz")
def health(): return {"ok": True}

@app.get("/deals", response_class=HTMLResponse)
def deals(request: Request, level: str = "GOOD", min_below: int = 0, confidence: str = "", category: int = 0,
          brand: str = "", price_min: int = 0, price_max: int = 0, top: int = 0, in_stock: int = 1, q: str = "",
          sort: str = "score", advice: str = ""):
    return page(request, "list.html", "Deals", {}, level=level, min_below=min_below, confidence=confidence,
                category=category, brand=brand, price_min=price_min, price_max=price_max, top=top, in_stock=in_stock,
                q=q, sort=sort, advice=advice)

@app.get("/popular", response_class=HTMLResponse)
def popular(request: Request, level: str = "", min_below: int = 0, confidence: str = "", category: int = 0,
            brand: str = "", price_min: int = 0, price_max: int = 0, top: int = 0, in_stock: int = 0, q: str = "",
            sort: str = "popular", advice: str = ""):
    return page(request, "list.html", "Most popular", {}, level=level, min_below=min_below, confidence=confidence,
                category=category, brand=brand, price_min=price_min, price_max=price_max, top=top, in_stock=in_stock,
                q=q, sort=sort, advice=advice, limit=150)

@app.get("/watchlist")
def watchlist(): return RedirectResponse("/mine")

@app.get("/mine", response_class=HTMLResponse)
def mine(request: Request, msg: str = ""):
    c = db.conn(); out = []
    for l in c.execute("SELECT * FROM lists ORDER BY id").fetchall():
        items = c.execute("""SELECT li.*, a.price, a.verdict, json_extract(a.metrics,'$.bw.advice') adv, p.image FROM list_items li
                             LEFT JOIN assessments a ON a.product_id=li.product_id LEFT JOIN products p ON p.id=li.product_id
                             WHERE li.list_id=? ORDER BY li.added_at DESC""", (l["id"],)).fetchall()
        now = sum(i["price"] or 0 for i in items); then = sum((i["added_price"] or i["price"] or 0) for i in items)
        out.append(dict(l) | dict(n=len(items), now=now, change=now - then, images=[i["image"] for i in items if i["image"]][:4],
                   buy=sum(1 for i in items if i["adv"] == "BUY"), wait=sum(1 for i in items if i["adv"] == "WAIT")))
    log_rows = c.execute("""SELECT g.*, p.name FROM alerts_log g LEFT JOIN products p ON p.id=g.product_id
                            ORDER BY g.t DESC LIMIT 15""").fetchall()
    has_channel = bool(db.get_setting("ntfy_url") or db.get_setting("discord_webhook"))
    return T.TemplateResponse("mine.html", ctx(request, mylists=out, log=log_rows, has_channel=has_channel, msg=msg))

@app.get("/lists/{lid}", response_class=HTMLResponse)
def list_page(request: Request, lid: int, sort: str = "score", msg: str = ""):
    c = db.conn(); l = c.execute("SELECT * FROM lists WHERE id=?", (lid,)).fetchone()
    if not l: return RedirectResponse("/mine")
    rows, total = browse(list_id=lid, sort=sort)
    items = {r["product_id"]: dict(r) | {"rules": json.loads(r["rules"] or "[]")}
             for r in c.execute("SELECT * FROM list_items WHERE list_id=?", (lid,))}
    noprice = c.execute("""SELECT p.id, p.name, p.image, p.url FROM list_items li JOIN products p ON p.id=li.product_id
                           LEFT JOIN assessments a ON a.product_id=p.id WHERE li.list_id=? AND a.product_id IS NULL
                           ORDER BY p.name""", (lid,)).fetchall()
    return T.TemplateResponse("list_page.html", ctx(request, l=l, rows=rows, items=items, rules=alerts.RULES, sorts=SORTS, noprice=noprice,
                                                    f=dict(sort=sort), msg=msg))

@app.get("/import", response_class=HTMLResponse)
def import_page(request: Request, msg: str = ""):
    import os as _os, urllib.parse as _up
    js = open(_os.path.join(HERE, "static", "bookmarklet.js")).read().replace("__APP__", str(request.base_url).rstrip("/"))
    js = " ".join(l.strip() for l in js.splitlines())
    js = js.replace("%", "%25").replace("#", "%23")      # a bookmark address treats '#' as an anchor and '%' as an escape
    return T.TemplateResponse("import.html", ctx(request, msg=msg, last=db.get_setting("last_import"),
                                                 running=scheduler.running(), bookmarklet="javascript:" + js))

@app.post("/import")
def import_run(text: str = Form(""), list_id: int = Form(1), new_list: str = Form("")):
    import urllib.parse as _up
    c = db.conn()
    n = len(importer.parse(text))
    if not n: return RedirectResponse("/import?msg=Nothing to import", status_code=303)
    if new_list.strip():                     # an existing list of that name is reused, so importing the same list twice is harmless
        name = new_list.strip()[:60]
        row = c.execute("SELECT id FROM lists WHERE lower(name)=lower(?)", (name,)).fetchone()
        list_id = row["id"] if row else c.execute("INSERT INTO lists(name, created) VALUES(?, datetime('now'))", (name,)).lastrowid; c.commit()
    lname = (c.execute("SELECT name FROM lists WHERE id=?", (list_id,)).fetchone() or {"name": "list"})["name"]
    waits = importer.start(text, list_id)
    return RedirectResponse(f"/import?msg=Importing {n} products into {_up.quote(lname)} in the background"
                            + (", starting when the current update finishes" if waits else ""), status_code=303)

@app.post("/lists")
def list_create(name: str = Form(...)):
    c = db.conn(); c.execute("INSERT INTO lists(name, created) VALUES(?, datetime('now'))", (name.strip()[:60] or "List",)); c.commit()
    return RedirectResponse("/mine", status_code=303)

@app.post("/lists/{lid}/keep")
def list_keep(lid: int, text: str = Form(""), clear_targets: str = Form("")):
    kept, removed = importer.keep_only(lid, text, bool(clear_targets))
    return RedirectResponse(f"/lists/{lid}?msg=Kept {kept}, removed {removed}", status_code=303)

@app.post("/lists/{lid}/rename")
def list_rename(lid: int, name: str = Form(...)):
    db.conn().execute("UPDATE lists SET name=? WHERE id=?", (name.strip()[:60], lid)); db.conn().commit()
    return RedirectResponse(f"/lists/{lid}", status_code=303)

@app.post("/lists/{lid}/delete")
def list_delete(lid: int):
    c = db.conn()
    if lid != 1: c.execute("DELETE FROM list_items WHERE list_id=?", (lid,)); c.execute("DELETE FROM lists WHERE id=?", (lid,)); c.commit()
    return RedirectResponse("/mine", status_code=303)

def _track(pid, lid, target=0.0):
    c = db.conn(); a = c.execute("SELECT price FROM assessments WHERE product_id=?", (pid,)).fetchone()
    c.execute("""INSERT INTO list_items(list_id, product_id, added_at, added_price, target_price, rules) VALUES(?,?,datetime('now'),?,?,?)
                 ON CONFLICT(list_id, product_id) DO UPDATE SET target_price=COALESCE(excluded.target_price, target_price)""",
              (lid, pid, a["price"] if a else None, target or None, json.dumps(alerts.DEFAULT_RULES)))
    c.execute("UPDATE products SET watch=1 WHERE id=?", (pid,)); c.commit()

@app.post("/product/{pid}/track")
def product_track(pid: int, list_id: int = Form(1), target: str = Form(""), new_list: str = Form("")):
    c = db.conn()
    if new_list.strip():
        list_id = c.execute("INSERT INTO lists(name, created) VALUES(?, datetime('now'))", (new_list.strip()[:60],)).lastrowid; c.commit()
    t = float(target.replace(" ", "").replace(",", ".")) if target.strip() else 0
    _track(pid, list_id, t)
    return RedirectResponse(f"/product/{pid}?msg=Added to your list. You'll get alerts as set on the list page.", status_code=303)

@app.post("/lists/{lid}/items/{pid}")
def item_update(request: Request, lid: int, pid: int, target: str = Form(""), remove: str = Form(""), back: str = Form(""),
                rule_target: str = Form(""), rule_good: str = Form(""), rule_low: str = Form(""), rule_drop: str = Form("")):
    c = db.conn()
    if remove:
        c.execute("DELETE FROM list_items WHERE list_id=? AND product_id=?", (lid, pid))
        if not c.execute("SELECT 1 FROM list_items WHERE product_id=?", (pid,)).fetchone():
            c.execute("UPDATE products SET watch=0 WHERE id=?", (pid,))
    else:
        rules = [k for k, v in (("target", rule_target), ("good", rule_good), ("drop", rule_drop)) if v]
        t = float(target.replace(" ", "").replace(",", ".")) if target.strip() else None
        c.execute("UPDATE list_items SET target_price=?, rules=? WHERE list_id=? AND product_id=?", (t, json.dumps(rules), lid, pid))
    c.commit()
    if back.startswith("/product/"): return RedirectResponse(back + "?msg=Removed from the list", status_code=303)
    return RedirectResponse(f"/lists/{lid}", status_code=303)

@app.get("/product/{pid}", response_class=HTMLResponse)
def product(request: Request, pid: int, msg: str = ""):
    c = db.conn(); q = "SELECT p.*, c.name AS cat FROM products p LEFT JOIN categories c ON c.id=p.category_id WHERE p.id=?"
    p = c.execute(q, (pid,)).fetchone()
    if not p:                     # not seen before (e.g. from browsing): read it from Prisjakt now, one request
        try: ingest.read_product_page(pid); ingest.assess_product(pid); c.commit(); p = c.execute(q, (pid,)).fetchone()
        except Exception: p = None
    if not p: return T.TemplateResponse("missing.html", ctx(request, pid=pid, msg=msg))
    if not p["page_fetched_at"] or p["page_fetched_at"] < ingest.ago(0.25):
        try: ingest.read_product_page(pid); ingest.assess_product(pid); c.commit(); p = c.execute(q, (pid,)).fetchone()
        except Exception as e: msg = msg or f"Could not refresh from Prisjakt: {str(e)[:120]}"
    ingest.assess_product(pid); c.commit()
    a = c.execute("SELECT * FROM assessments WHERE product_id=?", (pid,)).fetchone()
    s = ingest.series(pid); m = json.loads(a["metrics"]) if a else {}
    off = c.execute("SELECT * FROM offers_cache WHERE product_id=?", (pid,)).fetchone()
    versions = []
    if p["category_id"]:
        try:      # score every version fresh first, so no stale price (e.g. from before a shop was ignored) wins
            ex = db.shop_filter()
            for r in c.execute("SELECT id, name FROM products WHERE category_id=?", (p["category_id"],)).fetchall():
                if r["id"] == pid or related.same_model(p["name"], r["name"]): ingest.assess_product(r["id"], ex)
            c.commit(); bundles.refresh(p["category_id"], only_family_of=pid); p = c.execute(q, (pid,)).fetchone()
        except Exception: logging.getLogger("dealfinder").exception("bundles")
        for r in c.execute("""SELECT p.id, p.name, p.image, a.price, a.verdict, a.vs_ref, p.extra_name, p.extra_value, p.extra_matched,
                              p.effective_price, p.best_value, p.family_id, p.unit_qty, p.unit FROM products p
                              JOIN assessments a ON a.product_id=p.id WHERE p.category_id=?""", (p["category_id"],)):
            if r["id"] == pid or related.same_model(p["name"], r["name"]): versions.append(dict(r))
        versions.sort(key=lambda r: r["effective_price"] or r["price"] or 1e12)
        if len(versions) < 2: versions = []
    in_lists = c.execute("SELECT l.id, l.name, li.target_price FROM list_items li JOIN lists l ON l.id=li.list_id WHERE li.product_id=?",
                         (pid,)).fetchall()
    series = None
    if not s.empty:
        sd = s.dropna(); prev = None; pts = []
        for d, v in sd.items():
            if v != prev: pts.append([d.strftime("%Y-%m-%d"), round(float(v))]); prev = v
        bwm = m.get("bw") or {}
        series = json.dumps(dict(pts=pts, end=sd.index[-1].strftime("%Y-%m-%d"), typ=m.get("typical"),
                                 sale=bwm.get("sale_price") or m.get("floor10")))
    return T.TemplateResponse("product.html", ctx(request, p=p, a=a, m=m, msg=msg, in_lists=in_lists, series=series,
        svg=chart.svg(s, m.get("typical"), m.get("floor10")), reasons=json.loads(a["reasons"]) if a else [],
        offers=json.loads(off["data"]) if off else None, offers_at=off["fetched_at"] if off else None,
        excluded=db.shop_filter(), low=float(s.min()) if not s.empty else None,
        hist_from=s.index[0].date() if not s.empty else None, versions=versions))

def _do(fn, back):
    try: fn(); return RedirectResponse(back, status_code=303)
    except (reef.BudgetExceeded, reef.ReefError, ValueError) as e:
        return RedirectResponse(f"{back}{'&' if '?' in back else '?'}msg={str(e)[:200]}", status_code=303)

def _add(pid):
    ingest.read_product_page(pid); ingest.assess_product(pid); db.conn().commit(); _track(pid, 1)

@app.post("/product/{pid}/add")
def product_add(pid: int): return _do(lambda: _add(pid), f"/product/{pid}")

@app.post("/settings/alertlevel")
def alert_level(level: str = Form("balanced")):
    if level in alerts.LEVELS: db.set_setting("alert_level", level)
    return RedirectResponse("/settings#alerts", status_code=303)

@app.post("/settings/notify")
def notify_settings(request: Request, ntfy_url: str = Form(""), discord_webhook: str = Form(""), test: str = Form("")):
    db.set_setting("ntfy_url", ntfy_url.strip()); db.set_setting("discord_webhook", discord_webhook.strip())
    base = str(request.base_url).rstrip("/"); db.set_setting("app_url", base)
    msg = "Saved"
    if test:
        res = alerts.send("Dealfinder test", "Alerts work. You'll get a message like this when a tracked product hits your target or becomes a good deal.", base)
        msg = "; ".join(f"{ch}: {'sent' if ok else 'failed (' + info + ')'}" for ch, ok, info in res) or "No channel set"
    return RedirectResponse(f"/settings?msg={msg}", status_code=303)

@app.post("/product/{pid}/extra")
def product_extra(pid: int, value: str = Form(""), back: int = Form(0)):
    v = value.replace(" ", "").replace(",", ".").replace("kr", "")
    db.conn().execute("UPDATE products SET extra_override=? WHERE id=?", (float(v) if v else None, pid)); db.conn().commit()
    cat = db.conn().execute("SELECT category_id FROM products WHERE id=?", (pid,)).fetchone()
    if cat and cat[0]: bundles.refresh(cat[0], only_family_of=pid)
    return RedirectResponse(f"/product/{back or pid}#versions", status_code=303)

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

_ext_cache = {}

def ext_search(q):
    """prisjakten.no's open search API (documented for agents, no key): a second opinion on today's price."""
    k = q.lower().strip(); hit = _ext_cache.get(k)
    if hit and hit[0] > ingest.ago(1 / 24): return hit[1]
    best = {}
    for r in bundles._search(q):
        if not r.get("lowest_price") or (r.get("similarity") or 0) < 0.25: continue
        k = (r.get("name") or "").lower().strip()               # their catalogue lists one product several times
        if k not in best or r["lowest_price"] < best[k]["lowest_price"]: best[k] = r
    res = list(best.values())[:8]
    _ext_cache[k] = (ingest.now(), res); return res

@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", remote: int = 0, msg: str = "", sort: str = "relevance"):
    found = None
    if q and remote and config.REEF_KEY:
        try: found = ingest.search_remote(q)
        except (reef.BudgetExceeded, reef.ReefError) as e: msg = str(e)
    rows, total = browse(q=q, sort=sort, limit=100) if q else ([], 0)
    cats, seen, ext = [], [], None
    toks = [t.lower() for t in re.findall(r"[\w.+-]+", q)]
    if toks:
        match = lambda name: all(t in (name or "").lower() for t in toks)
        idx = catindex() or {}
        tracked = {r[0] for r in db.conn().execute("SELECT id FROM categories WHERE tracked=1")}
        cats = sorted((n | {"tracked": n["id"] in tracked} for n in idx.values() if match(n["name"])),
                      key=lambda n: (not n["name"].lower().startswith(toks[0]), len(n["name"])))[:8]
        have = {r["id"] for r in rows}
        for (data,) in db.conn().execute("SELECT data FROM catpeek ORDER BY fetched DESC"):
            for p in json.loads(data).get("products", []):
                if p["id"] not in have and match(p.get("name")): have.add(p["id"]); seen.append(p)
        seen = seen[:12]
        try: ext = ext_search(q)
        except Exception: ext = []
    return T.TemplateResponse("search.html", ctx(request, q=q, rows=rows, total=total, found=found, msg=msg, sort=sort,
                              sorts={"relevance": ("Best match", "")} | SORTS, cats=cats, seen=seen, ext=ext, today=_dt.now().strftime("%d.%m.%Y")))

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
        audit=shop_audit(c), shops=", ".join(db.get_setting("excluded_shops", [])), trust_only=bool(db.get_setting("trust_only")),
        trusted=", ".join(db.get_setting("trusted_shops", config.TRUSTED_SHOPS)), pages=config.PAGES_PER_CATEGORY,
        alert_levels=alerts.LEVELS, alert_level=db.get_setting("alert_level") or "balanced",
        n_listed=db.conn().execute("SELECT COUNT(DISTINCT product_id) FROM list_items").fetchone()[0],
        ntfy_url=db.get_setting("ntfy_url") or "", discord_webhook=db.get_setting("discord_webhook") or "",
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

@app.post("/settings/categories/{cid}/set")
def cat_set(cid: int, on: str = Form("0"), name: str = Form("")):
    db.conn().execute("""INSERT INTO categories(id, name, tracked) VALUES(?,?,?)
                         ON CONFLICT(id) DO UPDATE SET tracked=excluded.tracked, name=COALESCE(categories.name, excluded.name)""",
                      (cid, name or None, 1 if on == "1" else 0)); db.conn().commit()
    return {"ok": True}

@app.post("/bulk")
def bulk(action: str = Form(...), ids: str = Form(""), from_list: int = Form(0), to: str = Form(""), new_list: str = Form("")):
    """Select mode: add several products to a list, or move/remove them from the list they are in."""
    c = db.conn(); pids = list(dict.fromkeys(int(x) for x in ids.split(",") if x.strip().isdigit()))
    if not pids or action not in ("add", "move", "remove"): return {"n": 0}
    to_id = to_name = None
    if action in ("add", "move"):
        if new_list.strip():
            name = new_list.strip()[:60]; row = c.execute("SELECT id FROM lists WHERE lower(name)=lower(?)", (name,)).fetchone()
            to_id = row["id"] if row else c.execute("INSERT INTO lists(name, created) VALUES(?, datetime('now'))", (name,)).lastrowid
        elif to.isdigit(): to_id = int(to)
        if not to_id: return {"n": 0}
        to_name = c.execute("SELECT name FROM lists WHERE id=?", (to_id,)).fetchone()["name"]
    for pid in pids:
        if action == "move" and from_list:          # keeps the price it was added at, its target and alert settings
            c.execute("""INSERT INTO list_items(list_id, product_id, added_at, added_price, target_price, rules)
                         SELECT ?, product_id, added_at, added_price, target_price, rules FROM list_items WHERE list_id=? AND product_id=?
                         ON CONFLICT(list_id, product_id) DO NOTHING""", (to_id, from_list, pid))
        elif action == "add": _track(pid, to_id)
        if action in ("move", "remove") and from_list and to_id != from_list:
            c.execute("DELETE FROM list_items WHERE list_id=? AND product_id=?", (from_list, pid))
            if not c.execute("SELECT 1 FROM list_items WHERE product_id=?", (pid,)).fetchone():
                c.execute("UPDATE products SET watch=0 WHERE id=?", (pid,))
    c.commit(); return {"n": len(pids), "list_id": to_id, "list_name": to_name}

_USED_SHOP = re.compile(config.USED_WORDS + r"|brukt|refurb|renew|swappie|back ?market", re.I)

def shop_audit(c, days=30, top=12):
    """Shops that most often set the lowest price in the last month, ignored ones left out."""
    ex = {s.lower() for s in db.get_setting("excluded_shops", [])}
    rows = c.execute("""SELECT p.product_id, p.shop, p.price FROM points p
        JOIN (SELECT product_id, MIN(price) m FROM points WHERE shop IS NOT NULL AND shop<>'' AND date>=date('now', ?)
              GROUP BY product_id) b ON b.product_id=p.product_id AND p.price=b.m
        WHERE p.shop IS NOT NULL AND p.shop<>'' AND p.date>=date('now', ?)""", (f"-{days} days",)*2).fetchall()
    n, seen = {}, set()
    for r in rows:
        if r["shop"].lower() in ex or (r["product_id"], r["shop"]) in seen: continue
        seen.add((r["product_id"], r["shop"])); n[r["shop"]] = n.get(r["shop"], 0) + 1
    tr = {s.lower() for s in db.get_setting("trusted_shops", config.TRUSTED_SHOPS)}
    out = [{"shop": k, "n": v, "used": bool(_USED_SHOP.search(k)), "trusted": k.lower() in tr} for k, v in n.items()]
    out.sort(key=lambda d: (not d["used"], -d["n"]))
    return [d for d in out if d["used"]] + [d for d in out if not d["used"]][:top]

@app.post("/settings/shops/ignore")
def shop_ignore(name: str = Form(...)):
    cur = db.get_setting("excluded_shops", [])
    if name.strip() and name.strip().lower() not in {s.lower() for s in cur}:
        db.set_setting("excluded_shops", cur + [name.strip()]); scheduler.queue(ingest.assess_all)
    return RedirectResponse(f"/settings?msg={quote(name)}%20ignored, re-scoring%20in%20the%20background#shops", status_code=303)

@app.post("/settings/shops")
def shops(text: str = Form("")):
    db.set_setting("excluded_shops", [s.strip() for s in text.split(",") if s.strip()]); scheduler.queue(ingest.assess_all)
    return RedirectResponse("/settings?msg=Ignored shops saved, re-scoring in the background#shops", status_code=303)

@app.post("/settings/trust")
def trust(on: str = Form(None), text: str = Form(None)):
    if on is not None: db.set_setting("trust_only", on == "1")
    if text is not None: db.set_setting("trusted_shops", [s.strip() for s in text.split(",") if s.strip()])
    scheduler.queue(ingest.assess_all)
    return RedirectResponse("/settings?msg=Trusted shops saved, re-scoring in the background#trust", status_code=303)

@app.post("/settings/shops/trust")
def shop_trust(name: str = Form(...)):
    cur = db.get_setting("trusted_shops", config.TRUSTED_SHOPS); low = {s.lower() for s in cur}
    cur = [s for s in cur if s.lower() != name.strip().lower()] if name.strip().lower() in low else cur + [name.strip()]
    db.set_setting("trusted_shops", cur)
    if db.get_setting("trust_only"): scheduler.queue(ingest.assess_all)
    return RedirectResponse("/settings#shops", status_code=303)

@app.post("/settings/refresh")
def refresh():
    ok = scheduler.run_now()
    return RedirectResponse("/settings?msg=" + ("Update started: it runs in the background, progress shows at the top"
                            if ok else "An update is already running"), status_code=303)

@app.post("/category/{cid}/update")
def category_update(cid: int, back: str = Form("/popular")):
    scheduler.run_now(lambda: (ingest.update_category(cid), ingest.set_progress("")))
    return RedirectResponse(back if back.startswith("/") else "/popular", status_code=303)
