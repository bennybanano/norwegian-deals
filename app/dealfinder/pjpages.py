"""Free data source: Prisjakt's public category and product pages (both allowed by prisjakt.no/robots.txt).
Polite: one request at a time, >= 3 s apart, honest user agent. Pages embed their data as a Next.js payload."""
import json, re, time, threading, urllib.request
from . import config
_lock = threading.Lock(); _last = [0.0]
BASE = "https://www.prisjakt.no"

def _get(path, want_url=False):
    with _lock:
        time.sleep(max(0, 3 - (time.time() - _last[0])))
        req = urllib.request.Request(BASE + path, headers={"User-Agent": config.UA, "Accept-Language": "nb-NO"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read().decode("utf-8", "replace")
                return (body, r.geturl()) if want_url else body
        finally: _last[0] = time.time()

def slug_for(cat_id):
    """Prisjakt redirects /category.php?k=<id> to /c/<slug>."""
    _, url = _get(f"/category.php?k={int(cat_id)}", want_url=True)
    m = re.search(r"/c/([^/?#]+)", url)
    return m.group(1) if m else None

def _js_unquote(s):
    """Decode the body of a single-quoted JavaScript string literal."""
    out, i, n = [], 0, len(s)
    simple = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
    while i < n:
        ch = s[i]
        if ch != "\\": out.append(ch); i += 1; continue
        nx = s[i + 1]
        if nx == "x": out.append(chr(int(s[i + 2:i + 4], 16))); i += 4
        elif nx == "u": out.append(chr(int(s[i + 2:i + 6], 16))); i += 6
        else: out.append(simple.get(nx, nx)); i += 2
    return "".join(out)

def _payload(html):
    """The page's embedded data as one searchable JSON-ish string. Category pages keep it in
    window.__REACT_QUERY_STATE__ = JSON.parse('...'); product pages in Next.js RSC chunks."""
    m = re.search(r"window\.__REACT_QUERY_STATE__\s*=\s*JSON\.parse\('(.*?)'\);\s*window\.", html, re.S)
    if m: return _js_unquote(m.group(1))
    out = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S):
        raw = re.sub(r"\\x([0-9a-fA-F]{2})", r"\\u00\1", m.group(1))
        try: out.append(json.loads('"' + raw + '"'))
        except Exception: pass
    return "".join(out)

def _array(s, key, start=0):
    i = s.find(f'"{key}":[', start)
    if i < 0: return None
    j = s.index("[", i); depth = 0; instr = False; esc = False
    for k in range(j, len(s)):
        ch = s[k]
        if instr:
            if esc: esc = False
            elif ch == "\\": esc = True
            elif ch == '"': instr = False
        elif ch == '"': instr = True
        elif ch == "[": depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0: return json.loads(s[j:k + 1])
    return None

def category(slug, offset=0):
    """Products on one category page in Prisjakt's default (popularity) order: up to 44 per page."""
    s = _payload(_get(f"/c/{slug}" + (f"?offset={offset}" if offset else "")))
    i = s.find('"__typename":"ProductsSlice"')
    prods = _array(s, "products", i) if i >= 0 else None
    cid = re.search(r'"categories":\[\{"id":"(\d+)"\}\]', s)
    path = _array(s, "categoryPath") or []
    out = []
    for p in prods or []:
        ps, pop, rv = p.get("priceSummary") or {}, p.get("popularity") or {}, p.get("userReviewSummary") or {}
        out.append(dict(id=int(p["id"]), name=p.get("name"), image=(p.get("productMedia") or p.get("media") or {}).get("first"),
                        price=ps.get("regular"), offer_count=ps.get("count"), rank=pop.get("inCategory"),
                        rank_total=pop.get("total"), in_stock=p.get("stockStatus") == "in_stock",
                        rating=rv.get("rating"), rating_count=rv.get("count"), brand=(p.get("brand") or {}).get("name")))
    parents = [dict(id=int(x["id"]), name=x["name"]) for x in path[:-1] if str(x.get("id", "")).isdigit()]
    return dict(category_id=int(cid.group(1)) if cid else None, name=path[-1].get("name") if path else None,
                parents=parents, products=out)

def product(pid):
    """3 months of lowest-price history (with shop), every shop offer, and basic details."""
    h = _get(f"/product.php?p={int(pid)}"); s = _payload(h)
    hist = _array(s, "historyItems") or []
    offers = []
    for r in _array(s, "offerRows") or []:
        if not isinstance(r.get("shop"), dict): continue
        offers.append(dict(shop=r["shop"]["name"], price=(r.get("price") or {}).get("amount"), name=r.get("name"),
                           condition=(r.get("condition") or "").lower(), stock=r.get("stockStatus"),
                           member=r.get("priceType") not in (None, "RegularPrice"),
                           url=f"{BASE}/product.php?p={int(pid)}"))
    import html as H
    title = re.search(r'<meta property="og:title" content="([^"]+)"', h) or re.search(r"<title>(.*?)</title>", h)
    image = re.search(r'<meta property="og:image" content="([^"]+)"', h)
    cat = re.search(r'"categoryName":"([^"]+)","categoryId":(\d+)', s)
    i = s.find('"category":{"path":[')
    cpath = [dict(id=int(x["id"]), name=x["name"]) for x in (_array(s, "path", i) if i >= 0 else None) or []
             if str(x.get("id", "")).isdigit()]
    return dict(history=[dict(date=x["date"], price=x["price"] / 100, shop=x.get("shopName"),
                              member=bool(x.get("isMembershipPrice"))) for x in hist],
                offers=offers, name=H.unescape(title.group(1)).split(" - fra ")[0].split(" - Sammenlign")[0].split(" | ")[0] if title else None,
                image=image.group(1) if image else None,
                category=(int(cat.group(2)), cat.group(1)) if cat else None, category_parents=cpath[:-1])
