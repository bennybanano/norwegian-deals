"""SQLite storage. One file in DATA_DIR; safe to back up while running (WAL)."""
import sqlite3, json, os, threading
from . import config
_local = threading.local()
SCHEMA = """
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT, tracked INTEGER DEFAULT 1, last_refresh TEXT, slug TEXT);
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY, name TEXT, brand TEXT, category_id INTEGER, image TEXT, url TEXT,
  rank_in_category INTEGER, rating REAL, rating_count INTEGER, offer_count INTEGER, lowest_price REAL,
  last_seen TEXT, history_fetched_at TEXT, history_starts TEXT, tracked INTEGER DEFAULT 1, page_fetched_at TEXT);
CREATE TABLE IF NOT EXISTS points(
  product_id INTEGER, date TEXT, price REAL, shop TEXT, member INTEGER DEFAULT 0, source TEXT,
  PRIMARY KEY(product_id, date, shop, price));
CREATE INDEX IF NOT EXISTS points_pid ON points(product_id, date);
CREATE TABLE IF NOT EXISTS assessments(
  product_id INTEGER PRIMARY KEY, computed_at TEXT, price REAL, verdict TEXT, score REAL, confidence TEXT,
  vs_ref REAL, typical REAL, saving REAL, days INTEGER, member INTEGER, reasons TEXT, metrics TEXT);
CREATE TABLE IF NOT EXISTS credits(day TEXT PRIMARY KEY, used INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS calls(t TEXT, action TEXT, params TEXT, status INTEGER, credits INTEGER, secs REAL);
CREATE TABLE IF NOT EXISTS offers_cache(product_id INTEGER PRIMARY KEY, fetched_at TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY CHECK (id=1), text TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS extras(name TEXT PRIMARY KEY, value REAL, matched TEXT, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS lists(id INTEGER PRIMARY KEY, name TEXT NOT NULL, created TEXT);
CREATE TABLE IF NOT EXISTS list_items(list_id INTEGER, product_id INTEGER, added_at TEXT, added_price REAL,
  target_price REAL, rules TEXT, state TEXT, PRIMARY KEY(list_id, product_id));
CREATE TABLE IF NOT EXISTS catindex(id INTEGER PRIMARY KEY, name TEXT, parent INTEGER);
CREATE TABLE IF NOT EXISTS catpeek(id INTEGER PRIMARY KEY, fetched TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS alert_memo(product_id INTEGER PRIMARY KEY, t TEXT, price REAL);
CREATE TABLE IF NOT EXISTS alerts_log(t TEXT, product_id INTEGER, list_id INTEGER, kind TEXT, message TEXT, sent INTEGER);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS runs(started TEXT, finished TEXT, summary TEXT);
"""
def conn():
    c = getattr(_local, "c", None)
    if c is None:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        c = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON")
        _local.c = c
    return c
def init():
    c = conn(); c.executescript(SCHEMA)
    for t, col in (("categories", "slug TEXT"), ("products", "page_fetched_at TEXT"), ("products", "rank_total INTEGER"),
                   ("products", "in_stock INTEGER"), ("products", "watch INTEGER DEFAULT 0"), ("categories", "path TEXT"), ("products", "family_id INTEGER"), ("products", "extra_name TEXT"),
                   ("products", "extra_value REAL"), ("products", "extra_matched TEXT"), ("products", "effective_price REAL"),
                   ("products", "best_value INTEGER DEFAULT 0"), ("products", "extra_override REAL"),
                   ("products", "unit_qty REAL"), ("products", "unit TEXT")):   # upgrades

        if col.split()[0] not in [r[1] for r in c.execute(f"PRAGMA table_info({t})")]:
            c.execute(f"ALTER TABLE {t} ADD COLUMN {col}")
    if not c.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
        c.executemany("INSERT INTO categories(id, name) VALUES(?, ?)", config.DEFAULT_CATEGORIES.items())
    if not c.execute("SELECT 1 FROM lists LIMIT 1").fetchone():          # default list; carry over the old watchlist
        c.execute("INSERT INTO lists(id, name, created) VALUES(1, 'Tracked', datetime('now'))")
        c.execute("""INSERT OR IGNORE INTO list_items(list_id, product_id, added_at, added_price, rules)
                     SELECT 1, p.id, datetime('now'), a.price, '["good","low","target"]' FROM products p
                     LEFT JOIN assessments a ON a.product_id=p.id WHERE p.watch=1""")
    if get_setting("excluded_shops") is None:
        set_setting("excluded_shops", config.DEFAULT_EXCLUDED_SHOPS); set_setting("used_shops_added", 1)
    elif not get_setting("used_shops_added"):           # older installs: add the second-hand shops once, keep user edits
        cur = get_setting("excluded_shops", [])
        set_setting("excluded_shops", cur + [x for x in config.USED_SHOPS if x not in cur]); set_setting("used_shops_added", 1)
        set_setting("rescore_needed", 1)
    c.commit()
def get_setting(key, default=None):
    r = conn().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default
def set_setting(key, value):
    conn().execute("INSERT OR REPLACE INTO settings VALUES(?, ?)", (key, json.dumps(value, ensure_ascii=False))); conn().commit()

class ShopFilter:
    """'shop in f' is True when a shop's prices must not count: it is ignored, or trust mode is on and it is not
    trusted. Shopless prices (category-page lowest) are never filtered here. Case-insensitive."""
    def __init__(self, excluded, trusted=None):
        self.excluded = {s.strip().lower() for s in excluded or []}
        self.trusted = {s.strip().lower() for s in trusted} if trusted is not None else None
    def __contains__(self, shop):
        if not shop: return False
        s = shop.strip().lower()
        return s in self.excluded or (self.trusted is not None and s not in self.trusted)
    def why(self, shop):
        if not shop: return None
        s = shop.strip().lower()
        return "ignored" if s in self.excluded else "untrusted" if self.trusted is not None and s not in self.trusted else None

def shop_filter():
    trusted = get_setting("trusted_shops", config.TRUSTED_SHOPS) if get_setting("trust_only") else None
    return ShopFilter(get_setting("excluded_shops", []), trusted)
