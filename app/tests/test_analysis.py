"""Logic checks on constructed price series (run: python -m pytest tests)."""
import pandas as pd
from dealfinder.analysis import assess, clean
END = pd.Timestamp("2026-11-30"); IDX = pd.date_range(end=END, periods=730, freq="D")
def ser(f): return pd.Series([f(i) for i in range(730)], index=IDX, dtype=float)

def test_recurring_sale_is_not_a_great_deal():      # 6000 with sales at 3000 twice a year, now 4000
    s = ser(lambda i: 3000 if (i % 180) in range(120, 141) else 6000); s.iloc[-5:] = 4000
    assert assess(s).verdict not in ("EXCEPTIONAL", "GOOD")
def test_first_real_cut_is_exceptional():           # flat 6000 for two years, now 4000
    s = ser(lambda i: 6000); s.iloc[-3:] = 4000
    assert assess(s).verdict == "EXCEPTIONAL"
def test_fake_sale_after_hike_is_normal():          # hiked to 6500 for three weeks, "sale" back to 5000
    s = ser(lambda i: 5000); s.iloc[-25:-4] = 6500; s.iloc[-4:] = 5000
    assert assess(s).verdict == "NORMAL"
def test_long_held_cut_is_new_regular_price():
    s = ser(lambda i: 6000); s.iloc[-60:] = 4500
    assert assess(s).verdict == "NORMAL"
def test_seasonal_drop_downgrades():                # cheaper than ever, but last year it fell 40% the month after
    s = ser(lambda i: 1000); s.iloc[365:396] = 600; s.iloc[-3:] = 900
    a = assess(s); assert a.verdict not in ("EXCEPTIONAL", "GOOD") and any("seasonal" in r for r in a.reasons)
def test_clean_drops_mismatched_offer_but_not_today():
    s = ser(lambda i: 2500); s.iloc[400:420] = 299; s.iloc[-1] = 300
    c, n = clean(s); assert n == 20 and c.iloc[410] == 2500 and c.iloc[-1] == 300

def test_short_history_caps_at_good():              # 90 days flat then a big cut: good, not exceptional
    s = ser(lambda i: 6000).iloc[-90:].copy(); s.iloc[-3:] = 4000
    assert assess(s).verdict == "GOOD"

from dealfinder.analysis import buy_or_wait
def test_frequent_sales_and_above_usual_says_wait():   # on sale every ~60 days, now 10% above usual
    s = ser(lambda i: 4000 if (i % 60) < 10 else 5000); s.iloc[-5:] = 5500
    assert buy_or_wait(s)["advice"] == "WAIT"
def test_rare_low_price_says_buy():                     # flat for two years, first real cut today
    s = ser(lambda i: 6000); s.iloc[-3:] = 4800
    assert buy_or_wait(s)["advice"] == "BUY"
def test_normal_price_rarely_on_sale_is_ok():
    s = ser(lambda i: 3000 + (i % 7))
    b = buy_or_wait(s); assert b["advice"] == "OK" and b["sale_chance30"] <= 0.2

def test_alerts_fire_once_per_product(tmp_path, monkeypatch):
    import json
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from dealfinder import config, db, alerts
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path)); monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.sqlite"))
    db._local.c = None; db.init(); c = db.conn(); sent = []
    monkeypatch.setattr(alerts, "send", lambda t, m, u=None: sent.append((t, m)) or [("test", True, "")])
    c.execute("INSERT INTO products(id, name) VALUES(1, 'Thing')")
    c.execute("INSERT INTO lists(id, name) VALUES(2, 'Gifts')")
    for lid in (1, 2):
        c.execute("INSERT INTO list_items VALUES(?, 1, 'x', 1000, 900, ?, NULL)", (lid, json.dumps(["target", "good", "low"])))
    def set_price(p, verdict):
        c.execute("INSERT OR REPLACE INTO assessments(product_id, price, verdict, metrics) VALUES(1, ?, ?, ?)",
                  (p, verdict, json.dumps({"low": 950, "vs_ref": 0.1, "bw": {"advice": "OK"}})))
    set_price(1000, "NORMAL"); alerts.check_all(); assert sent == []          # first check only records state
    set_price(880, "GOOD"); alerts.check_all(); assert len(sent) == 1         # one message, though in two lists
    assert "target" in sent[0][1]                                              # 10% off with no history length: not a "truly good" deal
    alerts.check_all(); assert len(sent) == 1                                  # no repeat while it stays true
    db._local.c = None

def test_bundle_extra_detection():
    from dealfinder.bundles import extract_extra as E
    assert E("Nintendo Switch 2", "Nintendo Switch 2 Bundle (inkl. Mario Kart World)") == ("Mario Kart World", 1)
    assert E("Nintendo Switch 2", "Nintendo Switch 2 Pokémon Pokopia Bundle") == ("Pokémon Pokopia", 1)
    assert E("Sony PlayStation 5 Slim (PS5) Digital Edition 825GB", "Sony PlayStation 5 (PS5) Slim Digital Edition (inkl. 2 DualSense)") == ("DualSense", 2)
    assert E("Nintendo Switch 2", "Nintendo Switch 2 - The Legend of Zelda 40th Anniversary Edition") is None   # edition, not a bundle

def test_import_line_parsing():
    from dealfinder.importer import parse
    r = parse("https://www.prisjakt.no/product.php?p=13101596 5500\n13101596; 5 500\nNintendo Switch 2 ; 5 500,-\nNintendo Switch 2")
    assert [x["kind"] for x in r] == ["link", "number", "name", "name"]
    assert [x["target"] for x in r] == [5500, 5500, 5500, None]       # a model number in a name is not a price
    assert r[2]["name"] == "Nintendo Switch 2" and r[3]["name"] == "Nintendo Switch 2"
