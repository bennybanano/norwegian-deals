from dealfinder.ingest import is_used, in_stock, offer_counts

NAME = "Nintendo Switch 2 + Mario Kart World"
OFFERS = [
    dict(shop="Bruktelektronikk", price=5790, name=NAME + " – Uåpnet", condition="new", stock="outofstock"),
    dict(shop="Elkjøp", price=6490, name=NAME, condition="new", stock="instock"),
    dict(shop="Komplett", price=6290, name=NAME, condition="new", stock="outofstock"),
    dict(shop="Refurbed", price=4990, name=NAME, condition="used", stock="instock"),
]

def test_used_and_out_of_stock_never_set_the_price():
    counts = [o for o in OFFERS if offer_counts(o, {"Telenor"})]
    assert [o["shop"] for o in counts] == ["Elkjøp", "Komplett"]
    best = min((o for o in counts if in_stock(o)), key=lambda o: o["price"])
    assert best["shop"] == "Elkjøp" and best["price"] == 6490

def test_used_words():
    assert is_used(dict(name="Brukt iPhone 15")) and is_used(dict(name="Demo-modell"))
    assert not is_used(dict(shop="Elkjøp", name=NAME, condition="new"))
    assert not offer_counts(OFFERS[1], {"Elkjøp"})

def test_trust_mode_filters_unknown_shops():
    from dealfinder.db import ShopFilter
    f = ShopFilter(["Telenor"], ["Elkjøp", "Komplett"])
    assert "Telenor" in f and "CS MEGASTORE" in f and "elkjøp" not in f and None not in f
    assert f.why("Telenor") == "ignored" and f.why("CS MEGASTORE") == "untrusted"
    off = ShopFilter(["Telenor"])
    assert "CS MEGASTORE" not in off and "Telenor" in off
    counts = [o["shop"] for o in OFFERS if offer_counts(o, ShopFilter([], ["Komplett"]))]
    assert counts == ["Komplett"]
