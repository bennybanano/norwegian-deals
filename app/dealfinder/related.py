"""Find other versions of the same product (bundles, editions, sizes) among stored products."""
import re
NOISE = {"inkl", "incl", "med", "with", "og", "and", "the", "bundle", "edition", "utgave", "-", "+"}
def tokens(name):
    t = re.sub(r"\(.*?\)", " ", (name or "").lower())
    t = re.sub(r"[^\w\s]", " ", t)
    return [w for w in t.split() if w not in NOISE]
def same_model(a, b):
    """Same model if the names share their first 3 words, or the first 2 when the 2nd has a digit
    (e.g. 'Samsung S90H' 55" vs 65"; 'Nintendo Switch 2' + bundles; but not 'Switch 2' vs 'Switch OLED')."""
    ta, tb = tokens(a), tokens(b); n = 0
    for x, y in zip(ta, tb):
        if x != y: break
        n += 1
    return n >= 3 or (n == 2 and any(ch.isdigit() for ch in ta[1]))
