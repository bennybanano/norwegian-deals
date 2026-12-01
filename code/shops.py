"""Ground truth: read price/stock straight from a shop's product page (schema.org JSON-LD or meta tags)."""
import json, re, time, urllib.request, urllib.error, html as H
UA = "personal-deal-research/0.1 (non-commercial price check)"
_last = {}
def fetch(url):
    host = url.split("/")[2]; time.sleep(max(0, 3 - (time.time() - _last.get(host, 0))))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html", "Accept-Language": "nb-NO,nb;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r: status, body = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e: status, body = e.code, ""
    except Exception as e: status, body = repr(e)[:60], ""
    _last[host] = time.time(); return status, body
def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values(): yield from _walk(v)
    elif isinstance(o, list):
        for v in o: yield from _walk(v)
def price_from_html(body):
    """Return (price, availability, method) from JSON-LD Offer, else meta tags."""
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', body, re.S):
        try: d = json.loads(H.unescape(m.group(1).strip()))
        except Exception: continue
        for o in _walk(d):
            if o.get("@type") in ("Offer", "AggregateOffer") and (o.get("price") or o.get("lowPrice")):
                return float(o.get("price") or o.get("lowPrice")), str(o.get("availability", "")).split("/")[-1], "jsonld"
    m = re.search(r'(?:product:price:amount|itemprop="price")[^>]*content="([\d.,]+)"', body) or \
        re.search(r'content="([\d.,]+)"[^>]*(?:product:price:amount|itemprop="price")', body)
    if m: return float(m.group(1).replace(",", ".")), None, "meta"
    return None, None, None
def check(url):
    st, body = fetch(url); p, av, how = price_from_html(body) if body else (None, None, None)
    return {"url": url, "http": st, "bytes": len(body), "price": p, "availability": av, "method": how,
            "checked": time.strftime("%Y-%m-%dT%H:%M:%S")}
