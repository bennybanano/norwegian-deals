import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
from fastapi.testclient import TestClient
from dealfinder import web, db

def test_pages_render_and_used_shop_flagged():
    db.init(); c = db.conn()
    c.execute("INSERT OR REPLACE INTO products(id, name) VALUES(900, 'Switch 2')")
    for shop, price in [("Bruktelektronikk Test", 5790), ("Elkjøp", 6490)]:
        c.execute("INSERT OR IGNORE INTO points VALUES(900, date('now'), ?, ?, 0, 'offers')", (price, shop))
    c.commit()
    with TestClient(web.app) as t:
        r = t.get("/settings"); assert r.status_code == 200
        assert "Bruktelektronikk Test" in r.text and "Looks used" in r.text
        assert t.get("/").status_code == 200
        r = t.post("/settings/shops/ignore", data={"name": "Bruktelektronikk Test"}, follow_redirects=False)
        assert r.status_code == 303
        assert "Bruktelektronikk Test" in db.get_setting("excluded_shops", [])

def test_browse_tree_offline(monkeypatch):
    db.init(); c = db.conn()
    c.executemany("INSERT OR REPLACE INTO catindex VALUES(?,?,?)",
                  [(1, "Telefon & GPS", None), (2, "Mobiltilbehør", 1), (3, "Kamera tilbehør", 2), (9, "Phones Beta", None), (10, "X", 9)])
    db.set_setting("catindex_at", "2999-01-01"); c.commit()
    page = dict(name="Kamera tilbehør", parents=[dict(id=1, name="Telefon & GPS")], children=[dict(id=103, name="Mobiltelefoner", logo=None)],
                products=[dict(id=77, name="Selfie Screen", image=None, price=916, offer_count=5)], has_next=False, page_size=24, category_id=3)
    from dealfinder import pjpages
    monkeypatch.setattr(pjpages, "category", lambda slug=None, offset=0, cid=None: page)
    with TestClient(web.app) as t:
        r = t.get("/categories"); assert r.status_code == 200
        assert "Telefon &amp; GPS" in r.text and "Phones Beta" not in r.text
        r = t.get("/categories/3"); assert r.status_code == 200
        assert "Selfie Screen" in r.text and "Mobiltelefoner" in r.text
        assert t.post("/settings/categories/3/set", data={"on": "1", "name": "Kamera tilbehør"}).status_code == 200
        assert c.execute("SELECT tracked FROM categories WHERE id=3").fetchone()[0] == 1

def test_trust_settings_roundtrip():
    with TestClient(web.app) as t:
        t.post("/settings/trust", data={"text": "Elkjøp, Komplett"}, follow_redirects=False)
        t.post("/settings/trust", data={"on": "1"}, follow_redirects=False)
        assert db.get_setting("trust_only") is True and db.get_setting("trusted_shops") == ["Elkjøp", "Komplett"]
        t.post("/settings/shops/trust", data={"name": "Obs"}, follow_redirects=False)
        assert "Obs" in db.get_setting("trusted_shops") and "Obs" not in db.shop_filter()
        r = t.get("/settings"); assert r.status_code == 200 and "Only count shops I trust" in r.text
        t.post("/settings/trust", data={"on": "0"}, follow_redirects=False); assert not db.get_setting("trust_only")

def test_search_words_any_order_and_sections(monkeypatch):
    db.init(); c = db.conn()
    c.execute("INSERT OR REPLACE INTO products(id, name, brand) VALUES(501, 'Nintendo Switch 2 Bundle (inkl. Mario Kart World)', 'Nintendo')")
    c.execute("INSERT OR REPLACE INTO assessments(product_id, price, verdict, metrics) VALUES(501, 6790, 'NORMAL', '{}')")
    c.execute("INSERT OR REPLACE INTO catindex VALUES(7001, 'Nintendo Switch spill', NULL)")
    c.execute("INSERT OR REPLACE INTO catpeek VALUES(7001, '2999-01-01', ?)",
              ('{"products":[{"id":502,"name":"Mario Kart World (Switch 2)","price":749,"offer_count":9}]}',))
    db.set_setting("catindex_at", "2999-01-01"); c.commit()
    from dealfinder import bundles
    monkeypatch.setattr(bundles, "_search", lambda q: [dict(name="Mario Kart World", slug="mkw", lowest_price=699, offer_count=4, similarity=0.9)])
    with TestClient(web.app) as t:
        r = t.get("/search", params={"q": "kart mario"})
        assert r.status_code == 200
        assert "Nintendo Switch 2 Bundle" in r.text and "Mario Kart World (Switch 2)" in r.text and "prisjakten.no/produkt/mkw" in r.text
        r = t.get("/search", params={"q": "nintendo spill"}); assert "Nintendo Switch spill" in r.text
