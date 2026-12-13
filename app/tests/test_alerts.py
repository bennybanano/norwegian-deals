import json, os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
from dealfinder import alerts, db

sent = []
alerts.send = lambda title, msg, url=None: sent.append((title, msg)) or [("test", True, "")]
HIST = {}
alerts.past_prices = lambda pid: HIST.get(pid, np.array([]))
STEADY = np.full(200, 1000.0)                          # a year at 1000 kr, never on sale
ROUTINE = np.tile([1000.0] * 20 + [500.0] * 5, 8)        # dips to 50% every few weeks

def setup(pid, price, hist=STEADY, stock=1, target=None, rules=("target", "good")):
    c = db.conn(); HIST[pid] = hist
    c.execute("INSERT OR REPLACE INTO products(id, name, in_stock) VALUES(?,?,?)", (pid, f"Product {pid}", stock))
    c.execute("DELETE FROM assessments WHERE product_id=?", (pid,))
    c.execute("INSERT INTO assessments(product_id, price, verdict, metrics) VALUES(?,?,?,?)", (pid, price, "NORMAL", "{}"))
    c.execute("INSERT OR IGNORE INTO list_items(list_id, product_id, added_at, target_price, rules) VALUES(1,?,datetime('now'),?,?)",
              (pid, target, json.dumps(list(rules))))
    c.commit()

def run():
    sent.clear(); return alerts.check_all()

def test_rule():
    db.init()
    ok = lambda h, p, d=None: alerts.rare_drop(h, p, d)[0]
    assert ok(STEADY, 740) and not ok(STEADY, 800)              # 26% off a steady price: yes; 20%: not on Balanced
    assert ok(STEADY, 800, 0.20)                                # ...but yes on More
    assert not ok(ROUTINE, 500) and not ok(ROUTINE, 600)        # "50% off" again on a product always on 50%: no
    assert ok(ROUTINE, 480)                                     # lower than anything in the past year: yes
    assert not ok(STEADY[:60], 500)                             # under 90 days of history: no

def test_quiet_and_batched():
    db.init()
    setup(1, 1000); setup(2, 1000)
    assert run() == 0                                       # first check only records state
    setup(1, 700); setup(2, 720)
    assert run() == 2 and len(sent) == 1 and "2 deals" in sent[0][0]   # one message for both
    assert "below usual" in sent[0][1]
    assert run() == 0                                       # still a deal: no repeat
    setup(1, 1000); run(); setup(1, 700)
    assert run() == 0                                       # same deal again within 30 days: quiet
    setup(1, 1000); run(); setup(1, 650)
    assert run() == 1                                       # 7% below the alerted price: alerts again

def test_out_of_stock_and_routine_quiet():
    db.init()
    setup(12, 1000, stock=0); setup(13, 1000, hist=ROUTINE); run()
    setup(12, 600, stock=0); setup(13, 500, hist=ROUTINE)
    assert run() == 0

def test_target_rearms():
    db.init()
    setup(20, 1200, target=1000); run()
    setup(20, 990, target=1000)
    assert run() == 1
    setup(20, 1010, target=1000); run()                     # only 1% back up: not re-armed
    db.conn().execute("DELETE FROM alert_memo"); db.conn().commit()
    setup(20, 980, target=1000)
    assert run() == 0
