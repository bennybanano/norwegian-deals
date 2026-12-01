"""ReefAPI (Prisjakt data) client with a hard credit budget. Every call is logged with its real charge."""
import json, time, urllib.request, urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo
from . import config, db
COST = {"search": 2, "category": 1, "product": 1, "offers": 1, "price_history": 2}
class BudgetExceeded(Exception): pass
class ReefError(Exception): pass

def _today(): return datetime.now(ZoneInfo(config.TZ)).strftime("%Y-%m-%d")
def used_today(): 
    r = db.conn().execute("SELECT used FROM credits WHERE day=?", (_today(),)).fetchone(); return r["used"] if r else 0
def used_month():
    r = db.conn().execute("SELECT COALESCE(SUM(used),0) s FROM credits WHERE day LIKE ?", (_today()[:7] + "%",)).fetchone()
    return r["s"]
def can_spend(n):
    return used_today() + n <= config.DAILY_CREDIT_CAP and used_month() + n <= config.MONTHLY_CREDIT_CAP

def call(action, **params):
    cost = COST[action]
    if not config.REEF_KEY: raise ReefError("REEFAPI_KEY is not set")
    if not can_spend(cost):
        raise BudgetExceeded(f"credit cap reached (today {used_today()}/{config.DAILY_CREDIT_CAP}, "
                             f"month {used_month()}/{config.MONTHLY_CREDIT_CAP})")
    params.setdefault("country", "no")
    req = urllib.request.Request(f"{config.REEF_URL}/{action}", data=json.dumps(params).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": config.REEF_KEY,
                                          "user-agent": config.UA})
    t0 = time.time(); status, body = None, {}
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r: status, body = r.status, json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            status = e.code
            try: body = json.loads(e.read())
            except Exception: body = {}
            if e.code < 500 and e.code != 429: break
        except Exception as e:
            status, body = 0, {"error": str(e)[:200]}
        time.sleep(2 ** attempt * 2)
    charged = int(((body or {}).get("meta") or {}).get("charged_credits", 0) or 0)
    c = db.conn()
    c.execute("INSERT INTO credits(day, used) VALUES(?, ?) ON CONFLICT(day) DO UPDATE SET used = used + ?",
              (_today(), charged, charged))
    c.execute("INSERT INTO calls VALUES(?,?,?,?,?,?)", (datetime.now().isoformat(timespec="seconds"), action,
              json.dumps(params), status, charged, round(time.time() - t0, 2)))
    c.commit()
    if status != 200 or not body.get("ok", True):
        raise ReefError(f"{action} failed: HTTP {status} {str(body.get('error') or body)[:200]}")
    return body.get("data") or {}
