"""Load the research data (120 popular products with full history) into a fresh database. Uses no credits."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dealfinder import db, ingest
src = sys.argv[1]
db.init(); d = json.load(open(src))
for pid, v in d.items():
    pid = int(pid)
    db.conn().execute("INSERT OR IGNORE INTO categories(id, name, tracked) VALUES(?,?,1)", (v["cat_id"], v["category"]))
    ingest.upsert_product(pid, name=v["name"], category_id=v["cat_id"], rank_in_category=v["rank"],
                          url=f"https://www.prisjakt.no/product.php?p={pid}",
                          image=f"https://pricespy-75b8.kxcdn.com/product/standard/280/{pid}.jpg")
    ingest.store_reef_history(pid, v["history"])
print("assessed", ingest.assess_all())
