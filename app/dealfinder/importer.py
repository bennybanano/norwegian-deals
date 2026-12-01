"""Bulk import into a list: Prisjakt links or product numbers, or names of products already in the app,
each optionally followed by a target price. Runs in the background (reading new product pages takes ~3 s each)."""
import json, re, threading, urllib.request, logging
from datetime import datetime, timezone
from . import db, ingest, config
log = logging.getLogger("dealfinder")
URL = re.compile(r"https?://\S+")

def _price(text):
    m = re.search(r"(\d[\d\s.]*\d|\d)\s*(?:,-|kr|nok)?\s*$", text.strip(), re.I)
    if not m: return None
    v = int(re.sub(r"\D", "", m.group(1)))
    return v if v >= 10 else None

def _pid_from_url(url):
    m = re.search(r"[?&]p=(\d+)", url) or re.search(r"/(?:p|product|produkt)/(\d{4,9})(?:\D|$)", url)
    if m: return int(m.group(1))
    try:   # share links (short links) redirect to the product page
        req = urllib.request.Request(url, headers={"User-Agent": config.UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            final, body = r.geturl(), r.read(400000).decode("utf-8", "replace")
        m = re.search(r"[?&]p=(\d+)", final) or re.search(r"product\.php\?p=(\d+)", body)
        return int(m.group(1)) if m else None
    except Exception: return None

def _toks(t): return set(re.findall(r"\w+", (t or "").lower()))

def similar(a, b, strict=False):
    """Names are the same product if nearly all words of the shorter name appear in the longer one
    (Prisjakt shows slightly different or cut-off names in different places)."""
    ta, tb = _toks(a), _toks(b)
    if min(len(ta), len(tb)) < 2: return (a or "").strip().lower() == (b or "").strip().lower()
    return len(ta & tb) / (max if strict else min)(len(ta), len(tb)) >= (0.9 if strict else 0.85)

def _by_name(name):
    rows = db.conn().execute("SELECT id, name FROM products WHERE name IS NOT NULL").fetchall()
    hits = [r for r in rows if similar(name, r["name"])]
    if not hits: return None
    t = _toks(name)
    return max(hits, key=lambda r: (len(t & _toks(r["name"])), -len(r["name"])))["id"]

def parse(text):
    """-> list of dicts: line, pid (or None), target, kind"""
    out = []
    for line in [l.strip() for l in text.splitlines() if l.strip()]:
        url = URL.search(line)
        if url:
            rest = line[url.end():]; out.append(dict(line=line, url=url.group(0), target=_price(rest), kind="link")); continue
        if re.fullmatch(r"\d{4,9}(\s*[;,\t]\s*.*)?", line):
            num, rest = (re.split(r"\s*[;,\t]\s*", line, maxsplit=1) + [""])[:2]
            out.append(dict(line=line, pid=int(num.strip()), target=_price(rest) if rest else None, kind="number")); continue
        name, target = line, None
        parts = re.split(r"\s*[;\t|]\s*|\s{2,}", line)
        if len(parts) >= 2 and _price(parts[-1]): name, target = " ".join(parts[:-1]), _price(parts[-1])
        out.append(dict(line=line, name=name, target=target, kind="name"))
    return out

def run(text, list_id):
    items = parse(text); results = []
    for i, it in enumerate(items, 1):
        ingest.set_progress(f"Importing {i} of {len(items)}")
        pid = it.get("pid")
        if it["kind"] == "link": pid = _pid_from_url(it["url"])
        if it["kind"] == "name": pid = _by_name(it["name"])
        if not pid:
            results.append(dict(line=it["line"], ok=False, why="not found: paste its Prisjakt link instead" if it["kind"] == "name" else "no product number in that link")); continue
        try:
            c = db.conn()
            if not c.execute("SELECT 1 FROM assessments WHERE product_id=?", (pid,)).fetchone():
                ingest.read_product_page(pid); ingest.assess_product(pid); c.commit()
            a = c.execute("SELECT a.price, p.name FROM assessments a JOIN products p ON p.id=a.product_id WHERE a.product_id=?", (pid,)).fetchone()
            c.execute("""INSERT INTO list_items(list_id, product_id, added_at, added_price, target_price, rules) VALUES(?,?,datetime('now'),?,?,?)
                         ON CONFLICT(list_id, product_id) DO UPDATE SET target_price=COALESCE(excluded.target_price, target_price), rules=excluded.rules""",
                      (list_id, pid, a["price"] if a else None, it.get("target"), json.dumps(["target", "good"])))
            c.execute("UPDATE products SET watch=1 WHERE id=?", (pid,)); c.commit()
            nm = c.execute("SELECT name FROM products WHERE id=?", (pid,)).fetchone()
            results.append(dict(line=it["line"], ok=True, pid=pid, name=(nm["name"] if nm and nm["name"] else str(pid)),
                                target=it.get("target"), noprice=not a))
        except Exception as e:
            results.append(dict(line=it["line"], ok=False, why=str(e)[:80]))
    ingest.set_progress("")
    db.set_setting("last_import", dict(at=datetime.now(timezone.utc).isoformat(timespec="seconds"), list_id=list_id, results=results))
    return results

def start(text, list_id):
    from . import scheduler
    return scheduler.queue(lambda: run(text, list_id))   # True if it waits for an update first


def _norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (t or "").lower())).strip()

def keep_only(list_id, text, clear_targets=True):
    """Keep only list items whose product name appears in pasted text (e.g. the text of Prisjakt's alert page).
    Long names may be cut short on that page, so a line that is the start of a name also counts."""
    lines = {_norm(l) for l in text.splitlines() if len(_norm(l)) >= 6}
    c = db.conn(); kept, removed = 0, 0
    for r in c.execute("""SELECT li.product_id, p.name FROM list_items li JOIN products p ON p.id=li.product_id
                          WHERE li.list_id=?""", (list_id,)).fetchall():
        n = _norm(r["name"])
        if n in lines or any(len(l) >= 20 and (n.startswith(l) or l.startswith(n)) for l in lines) \
                or any(len(l) >= 8 and similar(l, n, strict=True) for l in lines):
            kept += 1
            if clear_targets: c.execute("UPDATE list_items SET target_price=NULL WHERE list_id=? AND product_id=?", (list_id, r["product_id"]))
        else:
            removed += 1; c.execute("DELETE FROM list_items WHERE list_id=? AND product_id=?", (list_id, r["product_id"]))
            if not c.execute("SELECT 1 FROM list_items WHERE product_id=?", (r["product_id"],)).fetchone():
                c.execute("UPDATE products SET watch=0 WHERE id=?", (r["product_id"],))
    c.commit(); return kept, removed
