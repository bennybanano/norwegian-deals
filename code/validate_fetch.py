"""Step 0 data: top-10 popular products in 12 categories + their full ReefAPI price history (within free credits)."""
import json, reef
CATS = [148, 2865, 2831, 1672, 2336, 1428, 1865, 107, 1172, 1923, 1792, 401]
out = {}
for c in CATS:
    d = reef.call("category", category_id=c)
    data = d.get("data") or {}
    name = (data.get("category") or {}).get("name") if isinstance(data.get("category"), dict) else data.get("category")
    rows = sorted([r for r in (data.get("results") or []) if r.get("row_type", "product") == "product"], key=lambda r: r.get("popularity_rank_in_category") or 999)[:10]
    print(c, name, len(data.get("results") or []), flush=True)
    for r in rows:
        pid = r.get("product_id")
        h = reef.call("price_history", product_id=int(pid), time_range="all")
        out[str(pid)] = {"category": name, "cat_id": c, "name": r.get("title"), "rank": r.get("popularity_rank_in_category"),
                         "history": (h.get("data") or {})}
json.dump(out, open("../validation_histories.json", "w"), ensure_ascii=False)
print("products", len(out))
