// Generates the three AMOProf README diagrams as standalone SVGs (16:9, slide-ready).
// Usage: node docs/diagrams/make_diagrams.js docs/diagrams
const fs = require("fs");
const path = require("path");
const OUT = process.argv[2] || ".";

const FONT = "'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif";
const MONO = "'Cascadia Mono', Consolas, 'DejaVu Sans Mono', monospace";
const C = {
  ink: "#0f172a", sub: "#475569", faint: "#94a3b8", line: "#cbd5e1", card: "#ffffff", node: "#f1f5f9",
  engine: "#7c3aed", gpu: "#16a34a", dram: "#2563eb", os: "#475569", nvme: "#ea580c", nic: "#0891b2",
  store: "#db2777", prom: "#e6522c", amo: "#4338ca", amo2: "#1e3a8a", folder: "#b45309", report: "#0f766e",
};
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function text(x, y, s, { size = 14, weight = 400, fill = C.ink, anchor = "start", font = FONT, style = "" } = {}) {
  return `<text x="${x}" y="${y}" font-family="${font}" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}"${style ? ` font-style="${style}"` : ""}>${esc(s)}</text>`;
}

// ── icon glyphs, drawn white inside a 48×48 colored tile at (x, y) ─────────
const glyph = {
  gpu: (x, y) => `<rect x="${x + 8}" y="${y + 14}" width="32" height="18" rx="3" fill="none" stroke="#fff" stroke-width="2.2"/>
    <circle cx="${x + 17}" cy="${y + 23}" r="5" fill="none" stroke="#fff" stroke-width="2"/><circle cx="${x + 31}" cy="${y + 23}" r="5" fill="none" stroke="#fff" stroke-width="2"/>
    <path d="M${x + 12} ${y + 32}v5M${x + 18} ${y + 32}v5M${x + 24} ${y + 32}v5M${x + 30} ${y + 32}v5M${x + 36} ${y + 32}v5" stroke="#fff" stroke-width="2"/>`,
  dram: (x, y) => `<rect x="${x + 6}" y="${y + 15}" width="36" height="14" rx="2" fill="none" stroke="#fff" stroke-width="2.2"/>
    <rect x="${x + 10}" y="${y + 18}" width="5" height="8" fill="#fff"/><rect x="${x + 18}" y="${y + 18}" width="5" height="8" fill="#fff"/><rect x="${x + 26}" y="${y + 18}" width="5" height="8" fill="#fff"/><rect x="${x + 34}" y="${y + 18}" width="4" height="8" fill="#fff"/>
    <path d="M${x + 9} ${y + 29}v5M${x + 14} ${y + 29}v5M${x + 19} ${y + 29}v5M${x + 29} ${y + 29}v5M${x + 34} ${y + 29}v5M${x + 39} ${y + 29}v5" stroke="#fff" stroke-width="1.8"/>`,
  engine: (x, y) => `<path d="M${x + 24} ${y + 9}l14 7-14 7-14-7z" fill="#fff"/>
    <path d="M${x + 10} ${y + 23}l14 7 14-7M${x + 10} ${y + 30}l14 7 14-7" fill="none" stroke="#fff" stroke-width="2.4" stroke-linejoin="round"/>`,
  os: (x, y) => `<rect x="${x + 7}" y="${y + 10}" width="34" height="27" rx="3" fill="none" stroke="#fff" stroke-width="2.2"/>
    <path d="M${x + 7} ${y + 16}h34" stroke="#fff" stroke-width="2"/><path d="M${x + 13} ${y + 22}l5 4-5 4" fill="none" stroke="#fff" stroke-width="2.2"/><path d="M${x + 21} ${y + 31}h9" stroke="#fff" stroke-width="2.2"/>`,
  nvme: (x, y) => `<path d="M${x + 5} ${y + 17}h31l2 2v2h-2v2h2v2l-2 2h-31z" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"/>
    <rect x="${x + 9}" y="${y + 20}" width="9" height="6" fill="#fff"/><rect x="${x + 21}" y="${y + 20}" width="9" height="6" fill="#fff"/>
    ${text(x + 24, y + 40, "NVMe", { size: 9, weight: 700, fill: "#fff", anchor: "middle" })}`,
  nic: (x, y) => `<circle cx="${x + 24}" cy="${y + 12}" r="4.5" fill="#fff"/><circle cx="${x + 11}" cy="${y + 34}" r="4.5" fill="#fff"/><circle cx="${x + 37}" cy="${y + 34}" r="4.5" fill="#fff"/>
    <path d="M${x + 24} ${y + 12}L${x + 11} ${y + 34}L${x + 37} ${y + 34}Z" fill="none" stroke="#fff" stroke-width="2.2"/>`,
  store: (x, y) => `<ellipse cx="${x + 24}" cy="${y + 13}" rx="13" ry="4.5" fill="none" stroke="#fff" stroke-width="2.2"/>
    <path d="M${x + 11} ${y + 13}v20c0 2.5 6 4.5 13 4.5s13-2 13-4.5v-20M${x + 11} ${y + 23}c0 2.5 6 4.5 13 4.5s13-2 13-4.5" fill="none" stroke="#fff" stroke-width="2.2"/>`,
  prom: (x, y) => `<path d="M${x + 24} ${y + 7}c3 6 9 9 9 17a9 9 0 0 1-18 0c0-4 2-6 4-8 0 3 1 5 3 6-1-5 0-10 2-15z" fill="#fff"/>
    <rect x="${x + 13}" y="${y + 35}" width="22" height="3" rx="1" fill="#fff"/><rect x="${x + 16}" y="${y + 40}" width="16" height="3" rx="1" fill="#fff"/>`,
  folder: (x, y) => `<path d="M${x + 6} ${y + 14}h13l4 4h19v19h-36z" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"/>
    <path d="M${x + 12} ${y + 25}h24M${x + 12} ${y + 30}h24" stroke="#fff" stroke-width="2"/>`,
  report: (x, y) => `<path d="M${x + 11} ${y + 7}h19l8 8v26h-27z" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"/>
    <rect x="${x + 15}" y="${y + 29}" width="4" height="8" fill="#fff"/><rect x="${x + 22}" y="${y + 24}" width="4" height="13" fill="#fff"/><rect x="${x + 29}" y="${y + 19}" width="4" height="18" fill="#fff"/>`,
  gear: (x, y, s = 1) => {
    let d = ""; const cx = x, cy = y, R = 13 * s, r = 9.5 * s;
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4, w = 0.2;
      const p = [[R, a - w], [R, a + w], [r, a + 0.32], [r, a + Math.PI / 4 - 0.32]];
      d += (i ? "L" : "M") + p.map(([rr, aa]) => `${(cx + rr * Math.cos(aa)).toFixed(1)} ${(cy + rr * Math.sin(aa)).toFixed(1)}`).join("L");
    }
    return `<path d="${d}Z" fill="#fff"/><circle cx="${cx}" cy="${cy}" r="${4.2 * s}" fill="${C.amo}"/>`;
  },
};

function tile(x, y, kind, color) {
  return `<rect x="${x}" y="${y}" width="48" height="48" rx="11" fill="${color}"/>${glyph[kind](x, y)}`;
}

// Component card: icon, title, subtitle, and the collectors (mono) that read it.
const CW = 232, CH = 122;
function component(x, y, { kind, color, title, sub, coll = [], ghost = false }) {
  if (ghost) {
    return `<g><rect x="${x}" y="${y}" width="${CW}" height="${CH}" rx="14" fill="none" stroke="${C.faint}" stroke-width="1.6" stroke-dasharray="6 5"/>
      <g opacity="0.35">${tile(x + 14, y + 14, kind, C.faint)}</g>
      ${text(x + 74, y + 34, title, { size: 16, weight: 700, fill: C.faint })}
      ${text(x + 74, y + 54, sub, { size: 12.5, fill: C.faint })}
      ${coll.map((c, i) => text(x + 16, y + 86 + i * 16, c, { size: 11.5, fill: C.faint, font: MONO })).join("")}</g>`;
  }
  return `<g filter="url(#sh)"><rect x="${x}" y="${y}" width="${CW}" height="${CH}" rx="14" fill="${C.card}" stroke="${C.line}"/></g>
    <rect x="${x}" y="${y + 14}" width="4" height="${CH - 28}" rx="2" fill="${color}"/>
    ${tile(x + 14, y + 14, kind, color)}
    ${text(x + 74, y + 34, title, { size: 16, weight: 700 })}
    ${text(x + 74, y + 54, sub, { size: 12.5, fill: C.sub })}
    ${coll.map((c, i) => text(x + 16, y + 84 + i * 16, c, { size: 11.5, fill: color === C.os ? "#334155" : color, font: MONO })).join("")}`;
}

function processCircle(cx, cy, l1, l2, l3) {
  return `<circle cx="${cx}" cy="${cy}" r="84" fill="url(#amoGlow)"/>
    <circle cx="${cx}" cy="${cy}" r="70" fill="url(#amoFill)" filter="url(#sh)"/>
    <circle cx="${cx}" cy="${cy}" r="76" fill="none" stroke="${C.amo}" stroke-width="1.6" stroke-dasharray="3 6"/>
    ${glyph.gear(cx, cy - 30, 1.05)}
    ${text(cx, cy + 3, l1, { size: 19, weight: 800, fill: "#fff", anchor: "middle" })}
    ${text(cx, cy + 23, l2, { size: 13.5, weight: 600, fill: "#e0e7ff", anchor: "middle" })}
    ${text(cx, cy + 40, l3, { size: 12, fill: "#c7d2fe", anchor: "middle", font: MONO })}`;
}

// Connector from a component card edge to the process circle, arrow into the process.
function wire(x1, y1, cx, cy, color, r = 78) {
  const dx = cx - x1, dy = cy - y1, L = Math.hypot(dx, dy);
  const x2 = cx - (dx / L) * r, y2 = cy - (dy / L) * r;
  return `<line x1="${x1}" y1="${y1}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${color}" stroke-width="2.6" stroke-linecap="round" marker-end="url(#arr-${color.slice(1)})"/>
    <circle cx="${x1}" cy="${y1}" r="4" fill="${color}"/>`;
}

function defs(colors) {
  const marks = [...new Set(colors)].map((c) =>
    `<marker id="arr-${c.slice(1)}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="${c}"/></marker>`).join("");
  return `<defs>
    <filter id="sh" x="-10%" y="-10%" width="120%" height="130%"><feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.12"/></filter>
    <radialGradient id="amoGlow"><stop offset="60%" stop-color="${C.amo}" stop-opacity="0.18"/><stop offset="100%" stop-color="${C.amo}" stop-opacity="0"/></radialGradient>
    <linearGradient id="amoFill" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6366f1"/><stop offset="1" stop-color="${C.amo2}"/></linearGradient>
    <linearGradient id="promFill" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f97316"/><stop offset="1" stop-color="#c2410c"/></linearGradient>
    ${marks}</defs>`;
}

function frame(w, h, title, subtitle, body, colors) {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
  ${defs(colors)}
  <rect width="${w}" height="${h}" fill="#ffffff"/>
  ${text(40, 52, title, { size: 28, weight: 800 })}
  ${text(40, 80, subtitle, { size: 15.5, fill: C.sub })}
  ${body}
</svg>`;
}

// ── a node: card, components around a central process ──────────────────────
// slots: tl, tr, ml, mr, bl, br → component specs (or null)
function nodeCard(x, y, w, h, host, role, slots, proc) {
  const pos = {
    tl: [x + 24, y + 66], tr: [x + w - CW - 24, y + 66],
    ml: [x + 24, y + 66 + 160], mr: [x + w - CW - 24, y + 66 + 160],
    bl: [x + 24, y + 66 + 320], br: [x + w - CW - 24, y + 66 + 320],
  };
  const cx = x + w / 2, cy = y + 66 + 160 + CH / 2;
  let s = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="22" fill="${C.node}" stroke="${C.line}" stroke-width="1.4"/>
    ${text(x + 26, y + 36, host, { size: 21, weight: 800 })}
    ${text(x + 26, y + 56, role, { size: 13.5, fill: C.sub })}`;
  const wires = [], cards = [];
  for (const [k, spec] of Object.entries(slots)) {
    if (!spec) continue;
    const [px, py] = pos[k];
    cards.push(component(px, py, spec));
    if (spec.ghost || spec.noWire) continue;
    const left = k[1] === "l";
    const ex = left ? px + CW : px, ey = py + CH / 2;
    wires.push(wire(ex, ey, cx, cy, spec.color));
  }
  s += wires.join("") + cards.join("") + processCircle(cx, cy, ...proc);
  return { svg: s, cx, cy, pos };
}

function pill(x, y, label, { fill = "#fff", stroke = C.line, color = C.ink, size = 12.5, weight = 600, w = null, font = FONT } = {}) {
  const width = w || Math.round(label.length * size * 0.58 + 22);
  return `<rect x="${x - width / 2}" y="${y - 13}" width="${width}" height="26" rx="13" fill="${fill}" stroke="${stroke}"/>
    ${text(x, y + 4.5, label, { size, weight, fill: color, anchor: "middle", font })}`;
}

// ── component specs shared by diagrams 1 and 2 ─────────────────────────────
const gpuNode = {
  tl: { kind: "engine", color: C.engine, title: "SGLang / vLLM", sub: "inference engine · :30000", coll: ["sglang · perf† · bpf†", "KV moves, TTFT/TPOT, queue"] },
  tr: { kind: "gpu", color: C.gpu, title: "GPU · HBM", sub: "8× A100 · L1 KV tier", coll: ["gpu · nvlink_pcie · nsys*", "util, HBM used, NVLink/PCIe"] },
  ml: { kind: "os", color: C.os, title: "Linux OS · CPU", sub: "kernel, memory pressure", coll: ["cpu · vmstat · swap_storm", "power · discard"] },
  mr: { kind: "nic", color: C.nic, title: "Network", sub: "NIC · RoCE / IB", coll: ["network", "PHY bytes, link, retransmits"] },
  bl: { kind: "nvme", color: C.nvme, title: "NVMe SSD", sub: "L3 local file store", coll: ["iostat · nvme_driver · smart", "queue_depth_sysfs · ssd_hw", "biolatency · blktrace*"] },
  br: { kind: "dram", color: C.dram, title: "Host DRAM", sub: "L2 KV tier", coll: ["dram (capacity)", "pcm* / amduprof_pcm* (BW)"] },
};
const memNode = (storeNote) => ({
  tl: { kind: "store", color: C.store, title: "Mooncake store", sub: "L3.5 KV store", coll: storeNote, noWire: true },
  tr: { kind: "os", color: C.os, title: "Linux OS · CPU", sub: "kernel, memory pressure", coll: ["cpu · vmstat · swap_storm", "power · busiest core"] },
  ml: { kind: "nic", color: C.nic, title: "Network", sub: "NIC · RoCE / IB", coll: ["network", "PHY bytes, link, retransmits"] },
  mr: { kind: "dram", color: C.dram, title: "DRAM + CXL", sub: "L3.5 memory tier", coll: ["dram · amduprof_pcm*", "DRAM vs CXL bandwidth"] },
  bl: { kind: "nvme", color: C.nvme, title: "NVMe SSD", sub: "L3.5 SSD tier", coll: ["iostat · nvme_driver · smart", "queue_depth_sysfs · ssd_hw", "blktrace*"] },
  br: { kind: "gpu", color: C.gpu, title: "No GPU", sub: "nothing to collect", coll: ["A4 / A5 collectors", "not started on this host"], ghost: true },
});
const ALLC = [C.engine, C.gpu, C.os, C.nic, C.nvme, C.dram, C.store, C.prom, C.amo, C.folder, C.report, C.ink, C.sub, C.faint];

function rdma(xa, xb, y) {
  return `<line x1="${xa}" y1="${y}" x2="${xb}" y2="${y}" stroke="${C.nic}" stroke-width="7" stroke-linecap="round"/>
    <line x1="${xa}" y1="${y}" x2="${xb}" y2="${y}" stroke="#fff" stroke-width="2" stroke-dasharray="7 7"/>
    ${pill((xa + xb) / 2, y, "RDMA", { fill: C.nic, stroke: C.nic, color: "#fff", size: 13, weight: 800, w: 70 })}
    ${text((xa + xb) / 2, y + 34, "KV backup", { size: 11.5, weight: 600, fill: C.nic, anchor: "middle" })}
    ${text((xa + xb) / 2, y + 49, "/ prefetch", { size: 11.5, weight: 600, fill: C.nic, anchor: "middle" })}`;
}

function legend(y, items) {
  let x = 40, s = "";
  for (const [sym, label] of items) {
    s += text(x, y, sym, { size: 13, weight: 700, fill: C.amo, font: MONO }) + text(x + 18, y, label, { size: 13, fill: C.sub });
    x += 34 + label.length * 6.9;
  }
  return s;
}

// ── Diagram 1: service mode + Prometheus ───────────────────────────────────
function d1() {
  const W = 1600, H = 900, ny = 290, nw = 720, nh = 548;
  const A = nodeCard(40, ny, nw, nh, "GPU node", "SGLang + HiCache", gpuNode, ["amoprof", "service", ":9101 /metrics"]);
  const B = nodeCard(840, ny, nw, nh, "Memory node", "Mooncake L3.5 store · no GPU", memNode(["exporter :9003 → Prometheus", "keys, hit bytes, promotion"]), ["amoprof", "service", ":9101 /metrics"]);
  const px = 800, py = 104, pw = 330, ph = 96;
  const busY = 240;
  const engX = A.pos.tl[0] + CW - 26, stoX = B.pos.tl[0] + CW - 26;
  let s = A.svg + B.svg;
  // scrape bus
  const drop = (x, y2, dashed, color, label) => `<path d="M${x} ${y2}V${busY}" stroke="${color}" stroke-width="3" ${dashed ? 'stroke-dasharray="7 6"' : ""} fill="none"/>
      <circle cx="${x}" cy="${y2}" r="4.5" fill="${color}"/>
      ${pill(x, dashed ? busY + 26 : (busY + y2) / 2, label, { color, stroke: color, size: 12, weight: 700, font: MONO })}`;
  s += `<path d="M${engX} ${busY}H${stoX + 0}M${A.cx} ${busY}H${B.cx}" stroke="${C.prom}" stroke-width="3" fill="none"/>
    <path d="M${px} ${busY}V${py + ph + 2}" stroke="${C.prom}" stroke-width="3" marker-end="url(#arr-${C.prom.slice(1)})"/>`;
  s += drop(A.cx, A.cy - 80, false, C.prom, "amoprof :9101");
  s += drop(B.cx, B.cy - 80, false, C.prom, "amoprof :9101");
  s += drop(engX, A.pos.tl[1], true, C.engine, "sglang :30000");
  s += drop(stoX, B.pos.tl[1], true, C.store, "mooncake :9003");
  // Prometheus node
  s += `<g filter="url(#sh)"><rect x="${px - pw / 2}" y="${py}" width="${pw}" height="${ph}" rx="18" fill="url(#promFill)"/></g>
    ${tile(px - pw / 2 + 18, py + 24, "prom", "rgba(255,255,255,0.18)")}
    ${text(px - pw / 2 + 82, py + 42, "Prometheus", { size: 22, weight: 800, fill: "#fff" })}
    ${text(px - pw / 2 + 82, py + 64, "PROM_HOST:9090 · one time base", { size: 13.5, fill: "#ffedd5" })}
    ${text(px - pw / 2 + 82, py + 81, "scrapes every target on one schedule", { size: 12, fill: "#fed7aa" })}`;
  s += rdma(A.pos.mr[0] + CW, B.pos.ml[0], A.pos.mr[1] + CH / 2);
  s += legend(H - 26, [["*", "opt-in flag (e.g. --enable-dram, --enable-blktrace)"], ["†", "PID-scoped, local engine only"], ["┅", "scraped by Prometheus directly"]]);
  return frame(W, H, "AMOProf deployment · service mode with Prometheus",
    "Each node runs amoprof service. Collectors read every layer; one Prometheus scrapes both nodes, so all series share one clock.", s, ALLC);
}

// ── Diagram 2: local collection ────────────────────────────────────────────
function d2() {
  const W = 1600, H = 900, ny = 150, nw = 720, nh = 680;
  const A = nodeCard(40, ny, nw, nh, "GPU node", "SGLang + HiCache", gpuNode, ["amoprof", "collect", "bounded run"]);
  const B = nodeCard(840, ny, nw, nh, "Memory node", "Mooncake L3.5 store · no GPU", memNode(["exporter :9003 is not read", "by collect → use Prometheus"]), ["amoprof", "collect", "bounded run"]);
  let s = A.svg + B.svg;
  const folder = (n, host) => {
    const fx = n.cx, fy = ny + 66 + 320 + CH + 50;
    return `<path d="M${n.cx} ${n.cy + 80}V${fy - 2}" stroke="${C.folder}" stroke-width="3" marker-end="url(#arr-${C.folder.slice(1)})"/>
      ${pill(n.cx, (n.cy + 80 + fy) / 2 - 40, "writes on stop", { color: C.folder, stroke: C.folder, size: 12, weight: 700 })}
      <g filter="url(#sh)"><rect x="${fx - 175}" y="${fy}" width="350" height="96" rx="16" fill="#fff" stroke="${C.folder}" stroke-width="1.6"/></g>
      ${tile(fx - 160, fy + 24, "folder", C.folder)}
      ${text(fx - 98, fy + 34, `local run dir on ${host}`, { size: 15.5, weight: 700 })}
      ${text(fx - 98, fy + 56, "metrics_run_*/raw/*.csv", { size: 12.5, fill: C.folder, font: MONO })}
      ${text(fx - 98, fy + 74, "summary.json · reports (optional)", { size: 12.5, fill: C.folder, font: MONO })}`;
  };
  s += folder(A, "GPU node") + folder(B, "memory node");
  s += rdma(A.pos.mr[0] + CW, B.pos.ml[0], A.pos.mr[1] + CH / 2);
  s += pill(800, 118, "stops on  --duration-s · --until-idle · --stop-file · --stop-url · Ctrl-C", { size: 13, weight: 600, color: C.sub, w: 640 });
  s += legend(H - 26, [["*", "opt-in flag (e.g. --enable-dram, --enable-blktrace)"], ["†", "PID-scoped, local engine only"], ["", "No Prometheus needed; each host keeps its own run directory"]]);
  return frame(W, H, "AMOProf deployment · local collection",
    "amoprof collect runs once per experiment on each node and writes CSVs and summaries to a local run directory.", s, ALLC);
}

// ── Diagram 3: analysis and report generation ──────────────────────────────
function d3() {
  const W = 1600, H = 900;
  let s = "";
  const src = (x, y, color, kind, title, lines, flags) => `<g filter="url(#sh)"><rect x="${x}" y="${y}" width="380" height="250" rx="18" fill="#fff" stroke="${color}" stroke-width="1.8"/></g>
      <rect x="${x}" y="${y + 18}" width="5" height="214" rx="2.5" fill="${color}"/>
      ${tile(x + 20, y + 26, kind, color)}
      ${text(x + 84, y + 50, title[0], { size: 20, weight: 800 })}
      ${text(x + 84, y + 70, title[1], { size: 13, fill: C.sub })}
      ${lines.map((l, i) => text(x + 24, y + 108 + i * 22, "• " + l, { size: 14, fill: C.ink })).join("")}
      ${flags.map((f, i) => text(x + 24, y + 190 + i * 19, f, { size: 12.5, fill: color, font: MONO })).join("")}`;
  s += text(40, 140, "1  DATA SOURCE", { size: 14, weight: 800, fill: C.faint });
  s += src(40, 156, C.prom, "prom", ["Prometheus", "service mode · both nodes"],
    ["GPU node and memory node together", "cross-host correlation on one clock", "any window, re-analyze any time"],
    ["--prometheus  --start  --end", "--prom-instance  --l35-instance", "--l35-storage-instance"]);
  s += text(220, 448, "and / or", { size: 15, weight: 700, fill: C.faint, anchor: "middle" });
  s += src(40, 474, C.folder, "folder", ["Local run dir", "collect mode · one node per dir"],
    ["full-resolution CSVs and traces", "works without Prometheus", "blktrace / LBA detail kept locally"],
    ["--run-dir ./metrics_run_*", "--prefer local | prometheus", "(winner when both have a metric)"]);
  // context inputs
  s += `<rect x="40" y="752" width="380" height="96" rx="16" fill="${C.node}" stroke="${C.line}"/>
    ${text(60, 782, "Context (optional)", { size: 15, weight: 700 })}
    ${text(60, 806, "--setup-details setup_details.json", { size: 12.5, fill: C.sub, font: MONO })}
    ${text(60, 826, "--model-path · --bench-summary", { size: 12.5, fill: C.sub, font: MONO })}`;
  // analyze process
  const ax = 500, ay = 156, aw = 600, ah = 692;
  s += text(ax, 140, "2  ANALYZE", { size: 14, weight: 800, fill: C.faint });
  s += `<g filter="url(#sh)"><rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" rx="22" fill="url(#amoFill)"/></g>
    ${glyph.gear(ax + 46, ay + 46, 1.25)}
    ${text(ax + 78, ay + 54, "amoprof analyze", { size: 26, weight: 800, fill: "#fff" })}
    ${text(ax + 78, ay + 78, "the same pipeline for every source", { size: 14, fill: "#c7d2fe" })}`;
  const steps = [
    ["Load & align", "every series on one time base; absent ≠ zero; coverage checks"],
    ["Canonical resolvers", "one value per quantity, plus its source (e.g. KV bytes/token)"],
    ["Cross-layer attribution", "rules over aligned series; bottlenecks ranked by |r| across layers"],
    ["Evidence & render", "counters, sources, rule behind every finding"],
  ];
  steps.forEach(([t, d], i) => {
    const sy = ay + 116 + i * 140;
    s += `<rect x="${ax + 30}" y="${sy}" width="${aw - 60}" height="104" rx="16" fill="rgba(255,255,255,0.11)" stroke="rgba(255,255,255,0.28)"/>
      <circle cx="${ax + 78}" cy="${sy + 52}" r="24" fill="#fff"/>
      ${text(ax + 78, sy + 61, String(i + 1), { size: 24, weight: 800, fill: C.amo, anchor: "middle" })}
      ${text(ax + 122, sy + 46, t, { size: 20, weight: 700, fill: "#fff" })}
      ${text(ax + 122, sy + 72, d, { size: 14, fill: "#e0e7ff" })}`;
    if (i < steps.length - 1) s += `<path d="M${ax + 78} ${sy + 104}v34" stroke="#fff" stroke-width="2.6" marker-end="url(#arr-ffffff)"/>`;
  });
  // source → analyze arrows
  s += `<path d="M420 281H${ax - 4}" stroke="${C.prom}" stroke-width="3.5" marker-end="url(#arr-${C.prom.slice(1)})"/>
    <path d="M420 599C460 599 460 420 ${ax - 4} 420" stroke="${C.folder}" stroke-width="3.5" fill="none" marker-end="url(#arr-${C.folder.slice(1)})"/>
    <path d="M420 800C470 800 470 560 ${ax - 4} 560" stroke="${C.faint}" stroke-width="2.4" stroke-dasharray="6 6" fill="none" marker-end="url(#arr-${C.faint.slice(1)})"/>`;
  // outputs
  const ox = 1230;
  s += text(ox, 140, "3  REPORT", { size: 14, weight: 800, fill: C.faint });
  s += `<g filter="url(#sh)"><rect x="${ox}" y="156" width="330" height="692" rx="22" fill="#fff" stroke="${C.report}" stroke-width="1.8"/></g>
    ${tile(ox + 20, 178, "report", C.report)}
    ${text(ox + 84, 202, "Combined HTML", { size: 21, weight: 800 })}
    ${text(ox + 84, 222, "one self-contained file", { size: 13, fill: C.sub })}`;
  const tabs = [
    ["Executive", "KPIs, top findings, source health,", "bottleneck analysis"],
    ["Interactive", "Plotly timelines and drill-down", "charts across all tiers"],
    ["End Report", "static deep dive: formulas,", "charts and per-chart takeaways"],
  ];
  tabs.forEach(([t, a, b], i) => {
    const ty = 270 + i * 150;
    s += `<rect x="${ox + 22}" y="${ty}" width="286" height="124" rx="14" fill="#f0fdfa" stroke="#99f6e4"/>
      <rect x="${ox + 22}" y="${ty}" width="110" height="30" rx="14" fill="${C.report}"/><rect x="${ox + 22}" y="${ty + 16}" width="110" height="14" fill="${C.report}"/>
      ${text(ox + 77, ty + 21, t, { size: 14, weight: 700, fill: "#fff", anchor: "middle" })}
      ${text(ox + 40, ty + 62, a, { size: 14, fill: C.ink })}
      ${text(ox + 40, ty + 84, b, { size: 14, fill: C.ink })}`;
  });
  s += text(ox + 22, 760, "Also:", { size: 14, weight: 700, fill: C.sub });
  s += text(ox + 22, 784, "amoprof compare  → runs side by side", { size: 12.5, fill: C.sub, font: MONO });
  s += text(ox + 22, 806, "amoprof aggregate → merge run dirs", { size: 12.5, fill: C.sub, font: MONO });
  s += `<path d="M${ax + aw} 502H${ox - 4}" stroke="${C.report}" stroke-width="3.5" marker-end="url(#arr-${C.report.slice(1)})"/>
    ${pill((ax + aw + ox) / 2, 474, "--combined-report", { color: C.report, stroke: C.report, size: 10.5, weight: 700, font: MONO, w: 124 })}`;
  return frame(W, H, "AMOProf analysis · from data to report",
    "Prometheus gives the cross-host view; a local run directory gives full-resolution detail for one node. Both feed one pipeline.", s, [...ALLC, "#ffffff"]);
}

fs.mkdirSync(OUT, { recursive: true });
for (const [n, f] of [["amoprof_deploy_prometheus.svg", d1], ["amoprof_deploy_local.svg", d2], ["amoprof_analyze_flow.svg", d3]]) {
  fs.writeFileSync(path.join(OUT, n), f());
  console.log("wrote", n);
}
