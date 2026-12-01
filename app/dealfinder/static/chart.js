/* Interactive price chart: ranges, expand to full screen, scrollable overview strip, touch/hover scrubbing,
   labelled usual/sale lines, live Avg/Low/High/Now for the visible window. No libraries. */
(function () {
  const root = document.getElementById("pchart"); if (!root) return;
  const D = JSON.parse(root.dataset.series), DAY = 864e5, NS = "http://www.w3.org/2000/svg";
  const pts = D.pts.map(([d, p]) => [Date.parse(d), p]), end = Date.parse(D.end), days = []; let j = 0;
  for (let t = pts[0][0]; t <= end; t += DAY) { while (j + 1 < pts.length && pts[j + 1][0] <= t) j++; days.push([t, pts[j][1]]); }
  const N = days.length, num = v => Math.round(v).toLocaleString("nb-NO").replace(/ |,/g, " "), kr = v => num(v) + " kr";
  const date = t => new Date(t).toLocaleDateString("nb-NO", { day: "numeric", month: "short", year: "numeric" });
  const q = s => root.querySelector(s), plot = q(".pc-plot"), tip = q(".pc-tip"), bar = q(".pc-ranges"), nav = q(".pc-nav"), stats = q(".pc-stats");
  const mk = (tag, a, p) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); p && p.appendChild(e); return e; };
  const ranges = [["1M", 30], ["3M", 91], ["6M", 182], ["1Y", 365], ["All", N]].filter(([l, n]) => l === "All" || n < N * 0.95);
  let span = N > 400 ? 365 : N, last = N - 1;
  ranges.forEach(([l, n]) => { const b = document.createElement("button"); b.type = "button"; b.textContent = l; b.dataset.n = n;
    b.onclick = () => { span = n; last = N - 1; draw(); }; bar.appendChild(b); });
  q(".pc-expand").onclick = () => { root.classList.toggle("pc-full"); document.body.classList.toggle("noscroll", root.classList.contains("pc-full")); draw(); };

  function draw() {
    span = Math.min(span, N); last = Math.max(span - 1, Math.min(N - 1, last));
    bar.querySelectorAll("button").forEach(b => b.classList.toggle("on", +b.dataset.n === span || (span === N && b.textContent === "All")));
    const view = days.slice(last - span + 1, last + 1), full = root.classList.contains("pc-full");
    const W = plot.clientWidth || 340, H = full ? Math.max(260, window.innerHeight - 260) : Math.round(Math.min(340, Math.max(240, W * 0.68)));
    const L = 44, R = 12, T = 18, B = 26, vals = view.map(d => d[1]);
    const lo0 = Math.min(...vals), hi0 = Math.max(...vals), avg = vals.reduce((a, b) => a + b, 0) / vals.length;
    stats.innerHTML = [["Avg", avg], ["Low", lo0], ["High", hi0], ["Now", view[view.length - 1][1]]].map(([k, v]) => `<div><small>${k}</small><b>${kr(v)}</b></div>`).join("");
    const refs = [D.typ, D.sale].filter(Boolean); let lo = Math.min(lo0, ...refs), hi = Math.max(hi0, ...refs); const pad = (hi - lo) * 0.12 || hi * 0.05; lo -= pad; hi += pad;
    const t0 = view[0][0], t1 = Math.max(t0 + DAY, view[view.length - 1][0]);
    const X = t => L + (t - t0) / (t1 - t0) * (W - L - R), Y = v => T + (hi - v) / (hi - lo) * (H - T - B);
    plot.innerHTML = ""; const s = mk("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart" }, plot);
    for (let i = 0; i < 4; i++) { const v = lo + (hi - lo) * (i + .5) / 4; mk("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: "grid" }, s);
      mk("text", { x: L - 6, y: Y(v) + 4, class: "ax", "text-anchor": "end" }, s).textContent = num(v); }
    const step = [1, 2, 3, 6, 12].find(k => (W - L - R) / (span / 30.4 / k) >= 46) || 12; let pm = -1;
    view.forEach(([t]) => { const d = new Date(t); if (d.getDate() === 1 && d.getMonth() % step === 0 && d.getMonth() !== pm) { pm = d.getMonth();
      mk("text", { x: X(t), y: H - 7, class: "ax", "text-anchor": "middle" }, s).textContent = d.toLocaleDateString("nb-NO", { month: "short" }) + (d.getMonth() === 0 ? " " + String(d.getFullYear()).slice(2) : ""); } });
    let path = `M${X(view[0][0]).toFixed(1)},${Y(view[0][1]).toFixed(1)}`;
    for (let i = 1; i < view.length; i++) if (view[i][1] !== view[i - 1][1]) path += `H${X(view[i][0]).toFixed(1)}V${Y(view[i][1]).toFixed(1)}`;
    path += `H${X(view[view.length - 1][0]).toFixed(1)}`;
    mk("path", { d: path + `V${H - B}H${L}Z`, class: "area" }, s);
    [[D.typ, "typ", "Usual"], [D.sale, "flr", "Sale"]].forEach(([v, c, label]) => { if (!v) return;
      mk("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: c }, s);
    });
    mk("path", { d: path, class: "line", pathLength: 1 }, s);
    [[D.typ, "typ", "Usual"], [D.sale, "flr", "Sale"]].forEach(([v, c, label]) => { if (!v) return;
      const g = mk("g", { class: "reflabel " + c }, s), txt = `${label} ${num(v)}`, w = txt.length * 6.3 + 12;
      mk("rect", { x: W - R - w, y: Y(v) - 9, width: w, height: 18, rx: 9 }, g);
      mk("text", { x: W - R - w / 2, y: Y(v) + 4, "text-anchor": "middle" }, g).textContent = txt; });
    let iLo = 0, iHi = 0; view.forEach((d, i) => { if (d[1] < view[iLo][1]) iLo = i; if (d[1] > view[iHi][1]) iHi = i; });
    [[iLo, "lo", 16], [iHi, "hi", -9]].forEach(([i, k, dy]) => { if (k === "hi" && view[iHi][1] === view[iLo][1]) return;
      const x = X(view[i][0]), y = Y(view[i][1]); mk("circle", { cx: x, cy: y, r: 3.5, class: "mk " + k }, s);
      mk("text", { x: Math.min(Math.max(x, L + 26), W - R - 30), y: y + dy, class: "mkl", "text-anchor": "middle" }, s).textContent = kr(view[i][1]); });
    mk("circle", { cx: X(view[view.length - 1][0]), cy: Y(view[view.length - 1][1]), r: 4.5, class: "now" }, s);
    const cross = mk("line", { y1: T, y2: H - B, class: "cross" }, s), dot = mk("circle", { r: 5.5, class: "hover" }, s);
    cross.style.display = dot.style.display = "none"; tip.hidden = true;
    const at = cx => { const r = s.getBoundingClientRect(), x = (cx - r.left) * W / r.width;
      const i = Math.max(0, Math.min(view.length - 1, Math.round((x - L) / (W - L - R) * (view.length - 1)))), [tt, v] = view[i];
      cross.setAttribute("x1", X(tt)); cross.setAttribute("x2", X(tt)); dot.setAttribute("cx", X(tt)); dot.setAttribute("cy", Y(v));
      cross.style.display = dot.style.display = ""; tip.hidden = false; const diff = D.typ ? (v - D.typ) / D.typ : 0;
      tip.innerHTML = `<b>${kr(v)}</b><span>${date(tt)}</span>` + (D.typ && Math.abs(diff) >= .01 ? `<em class="${diff < 0 ? "down" : "up"}">${diff < 0 ? "−" : "+"}${Math.round(Math.abs(diff) * 100)}% vs usual</em>` : "");
      tip.style.left = Math.min(Math.max(X(tt) / W * r.width, 70), r.width - 70) + "px"; };
    s.addEventListener("pointermove", e => at(e.clientX)); s.addEventListener("pointerdown", e => at(e.clientX));
    s.addEventListener("pointerleave", () => { cross.style.display = dot.style.display = "none"; tip.hidden = true; });
    drawNav(); requestAnimationFrame(() => setTimeout(() => root.classList.add("drawn"), 1700));
  }
  function drawNav() {                                   // overview strip: whole history + draggable window
    nav.hidden = span >= N; if (nav.hidden) return;
    const W = nav.clientWidth || 340, H = 46, all = days.map(d => d[1]), lo = Math.min(...all), hi = Math.max(...all) || 1;
    const X = i => i / (N - 1) * W, Y = v => 4 + (hi - v) / Math.max(1, hi - lo) * (H - 8);
    nav.innerHTML = ""; const s = mk("svg", { viewBox: `0 0 ${W} ${H}`, class: "navsvg" }, nav);
    let d = `M0,${Y(all[0])}`; for (let i = 1; i < N; i++) if (all[i] !== all[i - 1]) d += `H${X(i).toFixed(1)}V${Y(all[i]).toFixed(1)}`;
    d += `H${W}`; mk("path", { d: d + `V${H}H0Z`, class: "narea" }, s); mk("path", { d, class: "nline" }, s);
    const x0 = X(last - span + 1), x1 = X(last);
    mk("rect", { x: 0, y: 0, width: x0, height: H, class: "nshade" }, s); mk("rect", { x: x1, y: 0, width: W - x1, height: H, class: "nshade" }, s);
    mk("rect", { x: x0, y: 1, width: Math.max(8, x1 - x0), height: H - 2, rx: 6, class: "nwin" }, s);
    const move = e => { const r = s.getBoundingClientRect(), i = Math.round((e.clientX - r.left) / r.width * (N - 1));
      last = Math.max(span - 1, Math.min(N - 1, i + Math.floor(span / 2))); draw(); };
    s.addEventListener("pointerdown", e => { s.setPointerCapture(e.pointerId); move(e); s.onpointermove = move; });
    s.addEventListener("pointerup", () => { s.onpointermove = null; });
  }
  draw(); let rt; new ResizeObserver(() => { clearTimeout(rt); rt = setTimeout(draw, 120); }).observe(plot);
  document.addEventListener("keydown", e => { if (e.key === "Escape" && root.classList.contains("pc-full")) q(".pc-expand").click(); });
})();
