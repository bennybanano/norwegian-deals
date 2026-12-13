"""Pack size from a product name, for prices per kg, litre, piece or TB.
'Kaffe 6 x 500 g' -> (3.0, 'kg'); 'Cola 24 x 0,33 l' -> (7.92, 'l'); 'Bleier 36 stk' -> (36, 'stk');
'Samsung T7 2TB' in a storage category -> (2.0, 'tb'). None when the name gives no clear size."""
import re

NUM = r"(\d+(?:[.,]\d+)?)"
SIZE = {"kg": (1, "kg"), "g": (0.001, "kg"), "gr": (0.001, "kg"), "gram": (0.001, "kg"),
        "l": (1, "l"), "liter": (1, "l"), "litre": (1, "l"), "dl": (0.1, "l"), "cl": (0.01, "l"), "ml": (0.001, "l")}
COUNT_WORDS = r"stk|st|stykk|pk|pack|pakk|pakning|tabletter|tabl|kapsler|kaps|poser|ruller|rull|bleier|servietter|batterier|par"
STORAGE_CATS = re.compile(r"minnekort|minnepenn|usb-minne|ssd|harddisk|hard drive|ekstern lagring|lagring|nas-disk", re.I)
LABEL = {"kg": "kg", "l": "L", "stk": "stk", "tb": "TB"}

_multi = re.compile(rf"(?<![\w.,]){NUM}\s*[x×]\s*{NUM}\s*(kg|gram|gr|g|liter|litre|dl|cl|ml|l)\b", re.I)
_size = re.compile(rf"(?<![\w.,]){NUM}\s*(kg|gram|gr|g|liter|litre|dl|cl|ml|l)\b(?![\w-])", re.I)
_count = re.compile(rf"(?<![\w.,]){NUM}\s*-?\s*(?:{COUNT_WORDS})\b", re.I)
_packof = re.compile(r"\b(\d+)\s*-?\s*(?:p|pk|pack)\b|\b(\d+)\s*[x×]\s*(?![\d,.])", re.I)
_storage = re.compile(rf"(?<![\w.,]){NUM}\s*(tb|gb)\b", re.I)

def _f(s): return float(s.replace(",", "."))

def _size_of(text):
    m = _multi.search(text)
    if m:
        k, unit = SIZE[m.group(3).lower()]
        return _f(m.group(1)) * _f(m.group(2)) * k, unit
    m = _size.search(text)
    if m:
        u = m.group(2).lower(); v = _f(m.group(1))
        if u in ("g", "gr", "gram") and v < 10: return None      # "5G" phones, "4G" modems
        if u == "l" and m.group(2) == "L" and v < 0.1: return None
        k, unit = SIZE[u]
        n = _packof.search(text)                                                       # "4-pack 500 g"
        mult = int(n.group(1) or n.group(2)) if n and 1 < int(n.group(1) or n.group(2)) <= 200 else 1
        return v * k * mult, unit
    return None

def unit_of(name, category=""):
    if not name: return None
    text = name.replace(" ", " ")
    got = _size_of(text)
    if got:
        q, u = got
        if (u == "kg" and 0.005 <= q <= 500) or (u == "l" and 0.005 <= q <= 500): return round(q, 4), u
        return None
    m = _count.search(text)
    if m and 2 <= _f(m.group(1)) <= 5000: return _f(m.group(1)), "stk"
    if STORAGE_CATS.search(category or ""):
        m = _storage.search(text)
        if m:
            v = _f(m.group(1)) / (1000 if m.group(2).lower() == "gb" else 1)
            if 0.004 <= v <= 200: return round(v, 4), "tb"
    return None

def per_unit(price, qty, unit):
    """(value, 'kr/kg')-style pair for display, or None."""
    if not price or not qty or not unit: return None
    return price / qty, f"kr/{LABEL.get(unit, unit)}"
