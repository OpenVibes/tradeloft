// Price charts, on TradingView's Lightweight Charts: one stock, one day, or several stocks from the same start.
import { createChart, AreaSeries, BaselineSeries, CandlestickSeries, HistogramSeries, LineSeries, createSeriesMarkers, CrosshairMode } from "./vendor/charts.js";
import { TREND, SERIES, WORD } from "./draw.js";
import { calm, day, money, num, pct, price, tint } from "./core.js";

const INK = { get chalk() { return tint("chalk"); }, get quiet() { return tint("quiet"); }, get grid() { return tint("line", .55); }, get up() { return tint("up"); }, get down() { return tint("down"); } };
const base = (el, h) => createChart(el, {
  autoSize: true, height: h,
  layout: { background: { color: "transparent" }, textColor: INK.quiet, fontFamily: "Anek, sans-serif", fontSize: 12.500, attributionLogo: false, panes: { separatorColor: INK.grid } },
  grid: { vertLines: { color: INK.grid }, horzLines: { color: INK.grid } },
  rightPriceScale: { borderVisible: false, minimumWidth: 62 }, timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true, minBarSpacing: .05 },
  crosshair: { mode: CrosshairMode.Magnet, vertLine: { color: tint("chalk", .45), width: 1, style: 0, labelBackgroundColor: tint("bar") }, horzLine: { visible: false, labelVisible: false } },
  handleScale: { mouseWheel: false, axisPressedMouseMove: false }, handleScroll: { mouseWheel: false, vertTouchDrag: false }, localization: { locale: "en-IN" }, kineticScroll: { touch: !calm() },
});

/** The strip under a price chart: each day in the colour of the state its trend was in. strip: [[day, state], …] */
function stripes(chart, bars, strip) {
  const s = chart.addSeries(HistogramSeries, { priceScaleId: "strip", priceLineVisible: false, lastValueVisible: false, base: 0 });
  chart.priceScale("strip").applyOptions({ scaleMargins: { top: .965, bottom: 0 }, visible: false });
  const col = {}; let k = -1;
  s.setData(bars.map((b) => { while (k + 1 < strip.length && strip[k + 1][0] <= b[0]) k++; return { time: b[0], value: 1, color: k < 0 ? "transparent" : (col[strip[k][1]] ??= tint(TREND[strip[k][1]] || TREND.none)) }; }));
}

/** One stock over months or years. read(point|null) is told what the pointer is on. */
export function drawStock(el, doc, x, o = {}) {
  const chart = base(el, o.h || 380), bars = doc.bars, first = bars[0]?.[4];
  chart.priceScale("right").applyOptions({ scaleMargins: { top: .08, bottom: .12 }, mode: o.log ? 1 : 0 });
  const main = o.candles
    ? chart.addSeries(CandlestickSeries, { upColor: INK.up, downColor: INK.down, borderVisible: false, wickUpColor: INK.up, wickDownColor: INK.down, priceLineVisible: false })
    : chart.addSeries(AreaSeries, { lineColor: INK.chalk, lineWidth: 2, topColor: tint("chalk", .09), bottomColor: tint("chalk", 0), priceLineVisible: false, crosshairMarkerRadius: 4 });
  main.applyOptions({ priceFormat: { type: "custom", minMove: .0001, formatter: (v) => price(v, { ...x, kind: "index" }) } });
  main.setData(bars.map((b) => o.candles ? { time: b[0], open: b[1] ?? b[4], high: b[2] ?? b[4], low: b[3] ?? b[4], close: b[4] } : { time: b[0], value: b[4] }));
  for (const [k, c, w] of [["s50", tint("weak"), 1], ["s200", tint("back"), 1]]) if (doc[k]?.some((v) => v != null) && o.averages !== false) {
    const s = chart.addSeries(LineSeries, { color: c, lineWidth: w, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    s.setData(bars.flatMap((b, i) => doc[k][i] == null ? [] : [{ time: b[0], value: doc[k][i] }]));
  }
  if (doc.strip?.length) stripes(chart, bars, doc.strip);
  const days = new Set(bars.map((b) => b[0])), near = (d) => { for (let i = 0; i < 6; i++) { const t = new Date(Date.parse(d) + i * 864e5).toISOString().slice(0, 10); if (days.has(t)) return t; } };
  const marks = [...(doc.turns || []).filter((t) => t.state === "down" || t.state === "up").map((t) => ({ d: t.d, position: t.state === "up" ? "belowBar" : "aboveBar", shape: t.state === "up" ? "arrowUp" : "arrowDown", color: tint(TREND[t.state]), text: "" })),
    ...(doc.events || []).filter((e) => e.kind !== "dividend" || bars.length < 300).map((e) => ({ d: e.d, position: "belowBar", shape: "circle", color: INK.quiet, size: .6, text: { dividend: "", results: "R", split: "Split", bonus: "Bonus" }[e.kind] || "" }))]
    .map((m) => ({ ...m, time: near(m.d) })).filter((m) => m.time).sort((a, b) => a.time < b.time ? -1 : 1);
  createSeriesMarkers(main, marks);
  chart.timeScale().fitContent();
  const at = new Map(bars.map((b, i) => [b[0], i]));
  chart.subscribeCrosshairMove((p) => {
    const i = p.time && at.get(p.time); if (i == null) return o.read?.(null);
    let st = null; for (const [d, s] of doc.strip || []) { if (d > p.time) break; st = s; }
    const b = bars[i]; o.read?.({ d: b[0], c: b[4], o: b[1], h: b[2], l: b[3], v: b[5], from: (b[4] / first - 1) * 100, state: st, word: WORD[st], s50: doc.s50?.[i], s200: doc.s200?.[i] });
  });
  const lines = [], end = bars.at(-1);
  /** Today's price as it moves: q is a live quote. */
  const now = (q) => { if (!doc.live) return; const d = end[0], p = q.price; main.update(o.candles ? { time: d, open: q.open ?? p, high: Math.max(q.high ?? p, p), low: Math.min(q.low ?? p, p), close: p } : { time: d, value: p }); };
  return { now, stop: () => chart.remove(), levels(ls) { lines.splice(0).forEach((l) => main.removePriceLine(l)); for (const [v, t, c] of ls) if (v) lines.push(main.createPriceLine({ price: v, color: tint(c), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: t })); }, chart };
}

/** Today, against yesterday's close. */
export function drawDay(el, doc, x, o = {}) {
  const chart = base(el, o.h || 380), prev = doc.prev ?? doc.points[0]?.c;
  chart.applyOptions({ timeScale: { timeVisible: true, secondsVisible: false } });
  const off = -new Date().getTimezoneOffset() * 60;
  const s = chart.addSeries(BaselineSeries, { baseValue: { type: "price", price: prev }, topLineColor: INK.up, bottomLineColor: INK.down, topFillColor1: tint("up", .16), topFillColor2: tint("up", 0), bottomFillColor1: tint("down", 0), bottomFillColor2: tint("down", .16), lineWidth: 2, priceLineVisible: false });
  s.applyOptions({ priceFormat: { type: "custom", minMove: .0001, formatter: (v) => price(v, { ...x, kind: "index" }) } });
  s.setData(doc.points.map((p) => ({ time: p.t + off, value: p.c })));
  s.createPriceLine({ price: prev, color: INK.quiet, lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: "last close" });
  chart.timeScale().fitContent();
  chart.subscribeCrosshairMove((p) => { const v = p.seriesData.get(s); o.read?.(v ? { t: new Date((p.time - off) * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }), c: v.value, from: (v.value / prev - 1) * 100 } : null); });
  return { stop: () => chart.remove(), levels() {} };
}

/** Several stocks as total return from the same day. lines: {series: {id: [[day, percent], …]}} */
export function drawLines(el, lines, sym, o = {}) {
  const chart = base(el, o.h || 320), ids = Object.keys(lines.series), ser = {};
  chart.priceScale("right").applyOptions({ scaleMargins: { top: .08, bottom: .06 } });
  ids.forEach((id, i) => {
    const s = ser[id] = chart.addSeries(LineSeries, { color: tint(o.colors?.[id] || SERIES[i]), lineWidth: 2, priceLineVisible: false, title: sym[id], priceFormat: { type: "custom", minMove: .01, formatter: (v) => pct(v, 0) } });
    s.setData(lines.series[id].map(([d, v]) => ({ time: d, value: v })));
  });
  ser[ids[0]]?.createPriceLine({ price: 0, color: INK.quiet, lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: "" });
  chart.timeScale().fitContent();
  chart.subscribeCrosshairMove((p) => o.read?.(p.time ? { d: p.time, v: Object.fromEntries(ids.map((i) => [i, p.seriesData.get(ser[i])?.value])) } : null));
  return { stop: () => chart.remove(), only(id) { ids.forEach((i, k) => ser[i].applyOptions({ color: !id || i === id ? tint(o.colors?.[i] || SERIES[k]) : tint("quiet", .25), lineWidth: i === id ? 3 : 2 })); } };
}
/** Money over time: worth, paid, and the same money in the index. pts: [[day, worth, paid, index], …] */
export function drawMoney(el, pts, cur, o = {}) {
  const chart = base(el, o.h || 300), fmt = { type: "custom", minMove: 1, formatter: (v) => money(v, cur, { d: 0 }) }, at = new Map(pts.map((p) => [p[0], p])), still = { priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, priceFormat: fmt };
  chart.priceScale("right").applyOptions({ scaleMargins: { top: .08, bottom: .06 } });
  for (const [k, color, width, style] of [[2, "dim", 1, 2], [3, "back", 2, 0]]) chart.addSeries(LineSeries, { ...still, color: tint(color), lineWidth: width, lineStyle: style }).setData(pts.map((p) => ({ time: p[0], value: p[k] })));
  chart.addSeries(AreaSeries, { lineColor: INK.chalk, lineWidth: 2, topColor: tint("chalk", .09), bottomColor: tint("chalk", 0), priceLineVisible: false, crosshairMarkerRadius: 4, priceFormat: fmt }).setData(pts.map((p) => ({ time: p[0], value: p[1] })));
  chart.timeScale().fitContent();
  chart.subscribeCrosshairMove((p) => o.read?.(p.time ? at.get(p.time) || null : null));
  return { stop: () => chart.remove() };
}
export const readline = (p, x) => p ? `${p.d ? day(p.d, true) : p.t}: ${price(p.c, x)}, ${pct(p.from)} ${p.d ? "since the start" : "on last close"}${p.word ? `. ${p.word}` : ""}${p.v ? `. Volume ${num(p.v / 1e5, 1)} lakh` : ""}` : "";
