"""Extract data embedded in prisjakt.no product pages (Next.js RSC payload). Polite: >=3 s between requests."""
import json, re, time, urllib.request
UA = "personal-deal-research/0.1 (non-commercial test)"
_last=[0.0]
def fetch(pid, cache_dir="../src/pjnu_cache"):
    import os; os.makedirs(cache_dir, exist_ok=True); f=f"{cache_dir}/{pid}.html"
    if os.path.exists(f): return open(f, errors="ignore").read()
    time.sleep(max(0, 3 - (time.time()-_last[0])))
    req=urllib.request.Request(f"https://www.prisjakt.no/product.php?p={pid}", headers={"User-Agent":UA})
    with urllib.request.urlopen(req, timeout=40) as r: h=r.read().decode("utf-8","replace")
    _last[0]=time.time(); open(f,"w").write(h); return h
def _unescape_rsc(h):
    # RSC chunks are JS strings inside self.__next_f.push([1,"..."]); decode them
    out=[]
    for m in re.finditer(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', h, re.S):
        try: out.append(json.loads('"'+m.group(1)+'"'))
        except Exception: pass
    return "".join(out) or h.replace('\\"','"')
def _grab_array(s, key):
    i=s.find(f'"{key}":[')
    if i<0: return None
    j=s.index('[',i); depth=0
    for k in range(j,len(s)):
        c=s[k]
        if c=='[': depth+=1
        elif c==']':
            depth-=1
            if depth==0: return json.loads(s[j:k+1])
def parse(h):
    s=_unescape_rsc(h)
    items=_grab_array(s,"historyItems") or []
    name=re.search(r'<title>(.*?)</title>',h); 
    return {"name": name.group(1) if name else None, "history": items, "raw": s}
