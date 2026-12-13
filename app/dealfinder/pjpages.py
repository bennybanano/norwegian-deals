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
    body, url = _get(f"/category.php?k={int(cat_id)}", want_url=True)
    m = re.search(r"/c/([^/?#]+)", url)          # used to redirect; now serves the page, so read its own link
    m = m or re.search(r'rel="canonical" href="[^"]*/c/([^/?#"]+)', body) or re.search(r'href="https://www\.prisjakt\.no/c/([^/?#"]+)"', body)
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

def category(slug=None, offset=0, cid=None):
    """Products on one category page in Prisjakt's default (popularity) order. Older collection pages (/c/slug)
    hold 44 products; numbered category pages (category.php?k=id) hold 24 in a newer format. Reads both."""
    path = f"/c/{slug}" + (f"?offset={offset}" if offset else "") if slug else \
           f"/category.php?k={int(cid)}" + (f"&offset={offset}" if offset else "")
    s = _payload(_get(path))
    i = s.find('"__typename":"ProductsSlice"')
    if i >= 0:
        prods = _array(s, "products", i) or []
        cm = re.search(r'"categories":\[\{"id":"(\d+)"\}\]', s)
        path_ = _array(s, "categoryPath") or []
        has_next, page = len(prods) >= 44, 44
    else:
        j = s.find('"products":{"pageInfo"')
        prods = _array(s, "nodes", j) if j >= 0 else []
        nx = re.search(r'"hasNext":(true|false)', s[j:j + 400]) if j >= 0 else None
        has_next, page = bool(nx and nx.group(1) == "true"), 24
        k = s.find('"category":{"id"'); cm = re.search(r'"category":\{"id":"(\d+)"', s[k:k + 40]) if k >= 0 else None
        path_ = _array(s, "path", k) if k >= 0 else []
    out = []
    for p in prods or []:
        ps, pop, rv = p.get("priceSummary") or {}, p.get("popularity") or {}, p.get("userReviewSummary") or {}
        st = p.get("stockStatus")
        out.append(dict(id=int(p["id"]), name=p.get("name"), image=(p.get("productMedia") or p.get("media") or {}).get("first"),
                        price=ps.get("regular"), offer_count=ps.get("count"), rank=pop.get("inCategory"),
                        rank_total=pop.get("total"), in_stock=(st == "in_stock") if st else None,
                        rating=rv.get("rating"), rating_count=rv.get("count"), brand=(p.get("brand") or {}).get("name")))
    parents = [dict(id=int(x["id"]), name=x["name"]) for x in (path_ or [])[:-1] if str(x.get("id", "")).isdigit()]
    tree = _array(s, "categoryTree") or [{}]
    kids, seen = [], set()
    for k in (tree[0] or {}).get("children") or []:       # Prisjakt's own "popular subcategories", with icons
        i = str(k.get("id", "")).lstrip("v")
        if i.isdigit() and int(i) not in seen: seen.add(int(i)); kids.append(dict(id=int(i), name=k.get("name", "").strip(), logo=k.get("logo")))
    return dict(category_id=int(cm.group(1)) if cm else None, name=path_[-1].get("name") if path_ else None,
                parents=parents, products=out, has_next=has_next, page_size=page, children=kids)

def category_index():
    """Every Prisjakt category with its parent, from the A-Z page (one request).
    Returns [{id, name, parent}] with parent None for the top departments."""
    s = _payload(_get("/kategorier"))
    rows = re.findall(r'\{"id":"(\d+)","name":"((?:[^"\\]|\\.)+)","pathName":"([^"]+)","type":"CATEGORY"\}', s)
    key = lambda path: re.sub(r"--c\d+$", "", path)
    by_path = {key(p): int(i) for i, n, p in rows}
    out = {}
    for i, n, p in rows:
        segs = key(p).strip("/").split("/")
        parent = None
        for cut in range(len(segs) - 1, 0, -1):             # nearest ancestor Prisjakt lists; else the department
            parent = by_path.get("/" + "/".join(segs[:cut]))
            if parent: break
        out[int(i)] = dict(id=int(i), name=json.loads(f'"{n}"'), parent=parent if parent != int(i) else None)
    return list(out.values())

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
