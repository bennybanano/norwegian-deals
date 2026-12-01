/* Interactive price chart: range buttons, touch/hover scrubbing, low/high markers. No libraries. */
(function () {
  const el = document.getElementById("pchart"); if (!el) return;
  const D = JSON.parse(el.dataset.series), DAY = 864e5;
  const pts = D.pts.map(([d, p]) => [Date.parse(d), p]), end = Date.parse(D.end);
  const days = []; let j = 0;
  for (let t = pts[0][0]; t <= end; t += DAY) { while (j + 1 < pts.length && pts[j + 1][0] <= t) j++; days.push([t, pts[j][1]]); }
  const fmtKr = v => Math.round(v).toLocaleString("nb-NO").replace(/ |,/g, " ") + " kr";
  const fmtDate = t => new Date(t).toLocaleDateString("nb-NO", { day: "numeric", month: "short", year: "numeric" });
  const svgNS = "http://www.w3.org/2000/svg";
  const box = el.querySelector(".pc-plot"), tip = el.querySelector(".pc-tip"), bar = el.querySelector(".pc-ranges");
  const ranges = [["1M", 30], ["3M", 91], ["6M", 182], ["1Y", 365], ["All", 1e9]].filter(([l, n]) => l === "All" || n < days.length * 0.95);
  let span = days.length > 400 ? 365 : 1e9;
  ranges.forEach(([l, n]) => { const b = document.createElement("button"); b.type = "button"; b.textContent = l; b.className = "ghost";
    b.onclick = () => { span = n; draw(); }; b.dataset.n = n; bar.appendChild(b); });

  function el_(tag, attrs, parent) { const e = document.createElementNS(svgNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent && parent.appendChild(e); return e; }
  let view = [], X, Y, W, H;
  function draw() {
    bar.querySelectorAll("button").forEach(b => b.classList.toggle("on", +b.dataset.n === span));
    view = days.slice(-Math.min(span, days.length));
    W = box.clientWidth || 340; H = Math.max(180, Math.min(260, W * 0.55));
    const L = 44, R = 10, T = 14, B = 24;
    const vals = view.map(d => d[1]).concat([D.typ, D.sale].filter(Boolean));
    let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.1 || hi * 0.05; lo -= pad; hi += pad;
    X = t => L + (t - view[0][0]) / Math.max(DAY, view[view.length - 1][0] - view[0][0]) * (W - L - R);
    Y = v => T + (hi - v) / (hi - lo) * (H - T - B);
    box.innerHTML = ""; const s = el_("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart" }, box);
    for (let i = 0; i < 4; i++) { const v = lo + (hi - lo) * (i + .5) / 4, y = Y(v);
      el_("line", { x1: L, x2: W - R, y1: y, y2: y, class: "grid" }, s);
      el_("text", { x: L - 6, y: y + 4, class: "ax", "text-anchor": "end" }, s).textContent = Math.round(v).toLocaleString("nb-NO").replace(/ |,/g, " "); }
    const months = view.length > 200 ? 3 : 1; let last = -1;
    view.forEach(([t]) => { const d = new Date(t); if (d.getDate() === 1 && d.getMonth() % months === 0 && d.getMonth() !== last) { last = d.getMonth();
      el_("text", { x: X(t), y: H - 6, class: "ax", "text-anchor": "middle" }, s).textContent = d.toLocaleDateString("nb-NO", { month: "short" }) + (d.getMonth() === 0 ? " " + String(d.getFullYear()).slice(2) : ""); } });
    if (D.typ) el_("line", { x1: L, x2: W - R, y1: Y(D.typ), y2: Y(D.typ), class: "typ" }, s);
    if (D.sale) el_("line", { x1: L, x2: W - R, y1: Y(D.sale), y2: Y(D.sale), class: "flr" }, s);
    let path = `M${X(view[0][0])},${Y(view[0][1])}`;
    for (let i = 1; i < view.length; i++) if (view[i][1] !== view[i - 1][1]) path += `H${X(view[i][0]).toFixed(1)}V${Y(view[i][1]).toFixed(1)}`;
    path += `H${X(view[view.length - 1][0]).toFixed(1)}`;
    el_("path", { d: path + `V${H - B}H${L}Z`, class: "area" }, s);
    el_("path", { d: path, class: "line", pathLength: 1 }, s);
    let iLo = 0, iHi = 0; view.forEach((d, i) => { if (d[1] < view[iLo][1]) iLo = i; if (d[1] > view[iHi][1]) iHi = i; });
    [[iLo, "lo"], [iHi, "hi"]].forEach(([i, k]) => { if (view[iLo][1] === view[iHi][1] && k === "hi") return;
      const x = X(view[i][0]), y = Y(view[i][1]); el_("circle", { cx: x, cy: y, r: 3, class: "mk " + k }, s);
      const tx = el_("text", { x: Math.min(Math.max(x, L + 24), W - 34), y: k === "lo" ? y + 15 : y - 8, class: "mkl", "text-anchor": "middle" }, s);
      tx.textContent = fmtKr(view[i][1]); });
    el_("circle", { cx: X(view[view.length - 1][0]), cy: Y(view[view.length - 1][1]), r: 4, class: "now" }, s);
    const cross = el_("line", { y1: T, y2: H - B, class: "cross" }, s), dot = el_("circle", { r: 5, class: "hover" }, s);
    cross.style.display = dot.style.display = "none";
    function at(clientX) {
      const r = s.getBoundingClientRect(), x = (clientX - r.left) * W / r.width;
      const t = view[0][0] + (x - L) / (W - L - R) * (view[view.length - 1][0] - view[0][0]);
      const i = Math.max(0, Math.min(view.length - 1, Math.round((t - view[0][0]) / DAY))), [tt, v] = view[i];
      cross.setAttribute("x1", X(tt)); cross.setAttribute("x2", X(tt)); dot.setAttribute("cx", X(tt)); dot.setAttribute("cy", Y(v));
      cross.style.display = dot.style.display = ""; tip.hidden = false;
      const diff = D.typ ? (v - D.typ) / D.typ : 0;
      tip.innerHTML = `<b>${fmtKr(v)}</b><span>${fmtDate(tt)}</span>` + (D.typ && Math.abs(diff) >= .01 ? `<em class="${diff < 0 ? "down" : "up"}">${diff < 0 ? "−" : "+"}${Math.round(Math.abs(diff) * 100)}% vs usual</em>` : "");
      const px = X(tt) / W * r.width; tip.style.left = Math.min(Math.max(px, 70), r.width - 70) + "px";
    }
    s.addEventListener("pointermove", e => at(e.clientX)); s.addEventListener("pointerdown", e => at(e.clientX));
    s.addEventListener("pointerleave", () => { cross.style.display = dot.style.display = "none"; tip.hidden = true; });
  }
  draw(); let rt; new ResizeObserver(() => { clearTimeout(rt); rt = setTimeout(draw, 120); }).observe(box);
})();
