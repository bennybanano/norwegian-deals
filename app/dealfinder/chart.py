"""Server-side SVG price chart: no JavaScript, works offline."""
import pandas as pd
def svg(s: pd.Series, typical=None, floor=None, w=760, h=260, days=730):
    s = s.dropna()
    if s.empty: return ""
    s = s[s.index >= s.index[-1] - pd.Timedelta(days=days)]
    lo, hi = float(s.min()), float(s.max())
    for v in (typical, floor):
        if v: lo, hi = min(lo, v), max(hi, v)
    pad = (hi - lo) * 0.08 or hi * 0.05 or 1; lo, hi = lo - pad, hi + pad
    L, R, T, B = 64, 12, 12, 28
    x0, x1 = s.index[0], s.index[-1]; span = max((x1 - x0).days, 1)
    X = lambda d: L + (d - x0).days / span * (w - L - R)
    Y = lambda v: T + (hi - v) / (hi - lo) * (h - T - B)
    pts, prev = [], None
    for d, v in s.items():                       # step line: price holds until it changes
        if prev is not None and v != prev: pts.append(f"{X(d):.1f},{Y(prev):.1f}")
        pts.append(f"{X(d):.1f},{Y(v):.1f}"); prev = v
    out = [f'<svg viewBox="0 0 {w} {h}" class="chart" role="img" aria-label="Price history">']
    for i in range(5):                            # y grid
        v = lo + (hi - lo) * i / 4; y = Y(v)
        out.append(f'<line x1="{L}" x2="{w-R}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                   f'<text x="{L-6}" y="{y+4:.1f}" class="ax" text-anchor="end">{v:,.0f}</text>'.replace(",", " "))
    months = pd.date_range(x0.normalize() + pd.offsets.MonthBegin(1), x1, freq="3MS" if span > 200 else "MS")
    for m in months:
        out.append(f'<text x="{X(m):.1f}" y="{h-8}" class="ax" text-anchor="middle">{m.strftime("%b %y")}</text>')
    if typical: out.append(f'<line x1="{L}" x2="{w-R}" y1="{Y(typical):.1f}" y2="{Y(typical):.1f}" class="typ"/>'
                           f'<text x="{w-R-4}" y="{Y(typical)-4:.1f}" class="lbl" text-anchor="end">usual price</text>')
    if floor: out.append(f'<line x1="{L}" x2="{w-R}" y1="{Y(floor):.1f}" y2="{Y(floor):.1f}" class="flr"/>'
                         f'<text x="{w-R-4}" y="{Y(floor)+12:.1f}" class="lbl" text-anchor="end">typical sale price</text>')
    base_y = h - B
    out.append(f'<polygon points="{X(x0):.1f},{base_y} {" ".join(pts)} {X(x1):.1f},{base_y}" class="area"/>')
    out.append(f'<polyline points="{" ".join(pts)}" class="line" pathLength="1"/>')
    out.append(f'<circle cx="{X(x1):.1f}" cy="{Y(s.iloc[-1]):.1f}" r="4" class="now"/></svg>')
    return "".join(out)

def spark(values, typical=None, w=120, h=34):
    """Tiny trend line for list cards: last ~4 months, with the typical price as a dashed line."""
    v = [x for x in (values or []) if x is not None]
    if len(v) < 2: return ""
    lo, hi = min(v + ([typical] if typical else [])), max(v + ([typical] if typical else []))
    if hi == lo: hi = lo + 1
    X = lambda i: 2 + i / (len(v) - 1) * (w - 6); Y = lambda x: 3 + (hi - x) / (hi - lo) * (h - 6)
    pts = " ".join(f"{X(i):.1f},{Y(x):.1f}" for i, x in enumerate(v))
    t = f'<line x1="2" x2="{w-4}" y1="{Y(typical):.1f}" y2="{Y(typical):.1f}" class="s-typ"/>' if typical else ""
    area = f'<polygon points="2,{h} {pts} {X(len(v)-1):.1f},{h}" class="s-area"/>'
    return (f'<svg viewBox="0 0 {w} {h}" class="spark" aria-hidden="true">{area}{t}<polyline points="{pts}" class="s-line" pathLength="1"/>'
            f'<circle cx="{X(len(v)-1):.1f}" cy="{Y(v[-1]):.1f}" r="2.6" class="s-now"/></svg>')
