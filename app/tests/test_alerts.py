import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
from dealfinder import alerts, db

sent = []
alerts.send = lambda title, msg, url=None: sent.append((title, msg)) or [("test", True, "")]

def setup(pid, price, verdict="GOOD", vs=0.15, days=120, stock=1, target=None, rules=("target", "good")):
    c = db.conn()
    c.execute("INSERT OR REPLACE INTO products(id, name, in_stock) VALUES(?,?,?)", (pid, f"Product {pid}", stock))
    c.execute("DELETE FROM assessments WHERE product_id=?", (pid,))
    c.execute("INSERT INTO assessments(product_id, price, verdict, metrics) VALUES(?,?,?,?)",
              (pid, price, verdict, json.dumps({"vs_ref": vs, "days": days, "low": price * 0.9})))
    c.execute("INSERT OR IGNORE INTO list_items(list_id, product_id, added_at, target_price, rules) VALUES(1,?,datetime('now'),?,?)",
              (pid, target, json.dumps(list(rules))))
    c.commit()

def run():
    sent.clear(); return alerts.check_all()

def test_quiet_and_batched():
    db.init(); c = db.conn()
    setup(1, 1000, verdict="NORMAL", vs=0.0); setup(2, 500, verdict="NORMAL", vs=0.0)
    assert run() == 0                                       # first check only records state
    setup(1, 850, vs=0.15); setup(2, 430, vs=0.14)
    assert run() == 2 and len(sent) == 1 and "2 deals" in sent[0][0]   # one message for both
    assert run() == 0                                       # still good: no repeat
    setup(1, 1000, verdict="NORMAL", vs=0.0); run()         # back to normal...
    setup(1, 845, vs=0.155)
    assert run() == 0                                       # ...and good again within 14 days at about the same price: quiet
    setup(1, 1000, verdict="NORMAL", vs=0.0); run()
    setup(1, 790, vs=0.21)
    assert run() == 1                                       # 7% below the alerted price: alerts again

def test_bar():
    db.init()
    for pid, kw in ((10, dict(vs=0.06)), (11, dict(days=30)), (12, dict(stock=0)), (13, dict(verdict="FAIR-SALE"))):
        setup(pid, 1000, verdict="NORMAL", vs=0.0)
    run()
    for pid, kw in ((10, dict(vs=0.06)), (11, dict(days=30)), (12, dict(stock=0)), (13, dict(verdict="FAIR-SALE"))):
        setup(pid, 900, **{"verdict": "GOOD", **kw})
    assert run() == 0                                       # 6% off, short history, out of stock, routine sale: all quiet

def test_target_rearms():
    db.init()
    setup(20, 1200, verdict="NORMAL", vs=0.0, target=1000); run()
    setup(20, 990, verdict="NORMAL", vs=0.0, target=1000)
    assert run() == 1
    setup(20, 1010, verdict="NORMAL", vs=0.0, target=1000); run()   # only 1% back up: not re-armed
    db.conn().execute("DELETE FROM alert_memo"); db.conn().commit()
    setup(20, 980, verdict="NORMAL", vs=0.0, target=1000)
    assert run() == 0
