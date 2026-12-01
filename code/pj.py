"""Tiny client for prisjakten.no open endpoints (polite: 1 req/s, identifying UA)."""
import json, re, time, urllib.request, urllib.parse
UA = "personal-deal-research/0.1 (non-commercial test)"
BASE = "https://prisjakten.no"
_last = [0.0]
def _get(url, accept="application/json"):
    wait = 1.0 - (time.time() - _last[0])
    if wait > 0: time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=30) as r:
        _last[0] = time.time(); return r.read().decode("utf-8", "replace")
def search(q): return json.loads(_get(f"{BASE}/api/search?q={urllib.parse.quote(q)}"))
def product(pid): return json.loads(_get(f"{BASE}/api/products/{pid}"))
def page_md(path): return _get(BASE + path, accept="text/markdown")
def page_html(path): return _get(BASE + path, accept="text/html")
def mcp(tool, args):
    body = json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":tool,"arguments":args}}).encode()
    wait = 1.0 - (time.time() - _last[0]); time.sleep(max(0, wait))
    req = urllib.request.Request(BASE+"/api/mcp", data=body, headers={"User-Agent":UA,"Content-Type":"application/json","Accept":"application/json, text/event-stream"})
    with urllib.request.urlopen(req, timeout=60) as r:
        _last[0]=time.time(); t=r.read().decode()
    d = json.loads(re.search(r"(\{.*\})", t, re.S).group(1))
    return "\n".join(c.get("text","") for c in d["result"]["content"])

def history(slug):
    """Extract embedded price series [{'date','price','store'}] from a product page."""
    h = page_html(f"/produkt/{slug}")
    m = re.search(r'\\"data\\":(\[\{\\"date\\".*?\}\])', h)
    if not m: return []
    return json.loads(m.group(1).replace('\\"', '"'))
