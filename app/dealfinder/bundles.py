"""Bundle value: what does the extra in a bundle cost on its own, and which version is the best value?
Example: Switch 2 at 5 669 kr vs Switch 2 + Mario Kart World at 6 790 kr. Mario Kart World alone costs about
899 kr, so the bundle's console effectively costs 5 891 kr: worse value by 222 kr.
Extra prices come from the open prisjakten.no API (free, attribution required), cached for a week."""
import json, re, time, logging, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta
from . import db, config, related
log = logging.getLogger("dealfinder")
MARKERS = re.compile(r"\b(bundle|inkl\.?|inkludert|incl\.?|including|pakke|pack)\b|\s\+\s|\bmed\b", re.I)
NOISE = re.compile(r"\b(bundle|inkl\.?|inkludert|incl\.?|including|pakke|pack|med|edition|utgave|konsoll|spillkonsoll|og|and)\b|[()+,\-–]", re.I)
_last = [0.0]
# accessories and add-ons that share a game's name but are not the game itself
NOT_THE_THING = {"kontroller", "controller", "gamingkontroller", "headset", "pass", "dlc", "booster", "amiibo", "figur",
                 "figure", "deksel", "case", "bag", "veske", "cover", "kode", "code", "guide", "bok", "book", "plush", "bamse",
                 "genser", "poster", "skin", "lader", "charger", "stand", "holder", "kabel", "cable", "wheel", "ratt", "grip"}
PLATFORM_WORDS = {"switch", "2", "nintendo", "ps5", "ps4", "playstation", "5", "xbox", "series", "x", "s", "one", "pc",
                  "standard", "versjon", "version", "nordic", "norsk", "eu", "uk", "uk4", "edition", "spill", "game", "1"}

def extract_extra(base_name, name):
    """'Nintendo Switch 2 Bundle (inkl. Mario Kart World)' vs 'Nintendo Switch 2' -> ('Mario Kart World', 1).
    Returns None when the name has no bundle marker (a different size or a special edition is not a bundle)."""
    if not MARKERS.search(name): return None
    rest = name
    for w in base_name.split():                       # remove the base model's words once each
        rest = re.sub(r"(?i)(?<!\w)" + re.escape(w) + r"(?!\w)", " ", rest, count=1)
    rest = NOISE.sub(" ", rest)
    rest = re.sub(r"\s+", " ", rest).strip(" .:")
    qty = 1
    m = re.match(r"^(\d)\s*(x\s*)?(.+)$", rest)
    if m: qty, rest = int(m.group(1)), m.group(3)
    return (rest, qty) if len(rest) >= 3 else None

def _search(q):
    time.sleep(max(0, 1.0 - (time.time() - _last[0])))
    url = "https://prisjakten.no/api/search?" + urllib.parse.urlencode({"q": q})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": config.UA}), timeout=20) as r:
            return json.loads(r.read()).get("results") or []
    finally: _last[0] = time.time()

def value_of(extra, max_price):
    """Lowest current price of the extra on its own, or None. Cached for 7 days."""
    c = db.conn(); key = extra.lower()
    row = c.execute("SELECT * FROM extras WHERE name=?", (key,)).fetchone()
    if row and row["fetched_at"] > (datetime.now(timezone.utc) - timedelta(days=7)).isoformat():
        return row["value"], row["matched"]
    words = [w for w in re.findall(r"\w+", key) if len(w) > 2 or w.isdigit()]
    try: results = _search(extra)
    except Exception as e: log.warning("extra lookup %s: %s", extra, e); return (row["value"], row["matched"]) if row else (None, None)
    good = []
    for r in results:
        n = (r.get("name") or "").lower(); p = r.get("lowest_price"); toks = set(re.findall(r"\w+", n))
        if not p or p > max_price * 0.6 or MARKERS.search(n) or toks & (NOT_THE_THING - set(words)): continue
        if not all(w in toks or w in n for w in words): continue
        leftover = toks - set(re.findall(r"\w+", key)) - PLATFORM_WORDS
        good.append((len(leftover), 0 if (r.get("offer_count") or 0) > 0 else 1, p, r.get("name")))
    if good:
        best_fit = min(g[0] for g in good)
        close = [g for g in good if g[0] <= best_fit + 1]               # closest names only
        live = [g for g in close if g[1] == 0] or close
        pick = sorted(live, key=lambda g: g[2])[len(live) // 2]          # median price: robust to one odd offer
        value, matched = float(pick[2]), pick[3]
    else: value, matched = None, None
    c.execute("INSERT OR REPLACE INTO extras VALUES(?,?,?,?)", (key, value, matched, datetime.now(timezone.utc).isoformat()))
    c.commit(); return value, matched

def refresh(category_id=None, only_family_of=None):
    """Group each category's products into model families, value bundle extras, mark the best value."""
    c = db.conn()
    cats = [category_id] if category_id else [r[0] for r in c.execute("SELECT DISTINCT category_id FROM products WHERE category_id IS NOT NULL")]
    for cid in cats:
        prods = [dict(r) for r in c.execute("""SELECT p.id, p.name, a.price, p.extra_override FROM products p JOIN assessments a
                                               ON a.product_id=p.id WHERE p.category_id=? AND a.price IS NOT NULL""", (cid,))]
        seen = set()
        for p in sorted(prods, key=lambda x: len(x["name"] or "")):
            if p["id"] in seen or not p["name"]: continue
            fam = [q for q in prods if q["id"] not in seen and (q["id"] == p["id"] or related.same_model(p["name"], q["name"]))]
            if only_family_of and only_family_of not in [q["id"] for q in fam]: continue
            for q in fam: seen.add(q["id"])
            plain = [q for q in fam if not MARKERS.search(q["name"])]
            if not plain or len(fam) < 2: continue
            groups = {q["id"]: [q] for q in plain}                    # each plain version + the bundles built on it
            for q in fam:
                if q in plain: continue
                toks = set(related.tokens(q["name"]))
                base = max(plain, key=lambda b: (len(toks & set(related.tokens(b["name"]))), -len(b["name"])))
                groups[base["id"]].append(q)
            for gid, grp in groups.items():
                base = grp[0]
                for q in grp:
                    name, val, matched = None, None, None
                    ex = extract_extra(base["name"], q["name"]) if q is not base else None
                    if ex:
                        name, qty = ex
                        if q.get("extra_override") is not None: val, matched = q["extra_override"], "your value"
                        else:
                            v, matched = value_of(name, q["price"]); val = v * qty if v else None
                        if qty > 1: name = f"{qty}× {name}"
                    q["extra_name"], q["extra_value"], q["extra_matched"] = name, val, matched
                    q["effective"] = q["price"] - val if val else q["price"]
                has_bundle = any(q.get("extra_value") for q in grp)
                best = min(grp, key=lambda q: q["effective"])["id"] if has_bundle else None
                for q in grp:
                    c.execute("UPDATE products SET family_id=?, extra_name=?, extra_value=?, extra_matched=?, effective_price=?, best_value=? WHERE id=?",
                              (base["id"], q.get("extra_name"), q.get("extra_value"), q.get("extra_matched"), q["effective"], int(q["id"] == best), q["id"]))
    c.commit()
