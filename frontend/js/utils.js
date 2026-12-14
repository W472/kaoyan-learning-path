/* 通用格式化与绘图小工具 */
export const WEEK = ["日", "一", "二", "三", "四", "五", "六"];

export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const pct = v => Math.round(v * 100);
export const pad2 = n => String(n).padStart(2, "0");

export function fmtDate(d) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
export function parseDate(s) {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
}
export function addDays(s, n) {
  const d = parseDate(s);
  d.setDate(d.getDate() + n);
  return fmtDate(d);
}
export function diffDays(a, b) {
  return Math.round((parseDate(b) - parseDate(a)) / 86400000);
}
export function todayStr() {
  return fmtDate(new Date());
}
export function weekName(s) {
  return "周" + WEEK[parseDate(s).getDay()];
}
export function mmdd(s) {
  const d = parseDate(s);
  return `${d.getMonth() + 1}月${d.getDate()}日`;
}

export function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
  }[c]));
}

/* 内联事件参数中的 JS 单引号字符串转义 */
export function jsStr(s) {
  return String(s ?? "")
    .replace(/\\/g, "\\\\")
    .replace(/'/g, "\\'")
    .replace(/\r?\n/g, " ");
}

export function bar(v, color = "") {
  return `<div class="bar"><i style="width:${clamp(v, 0, 1) * 100}%;${color ? "background:" + color : ""}"></i></div>`;
}

const STOPS = [[0, "#e05555"], [0.35, "#e2833d"], [0.55, "#cfae33"], [0.75, "#2b9bd6"], [1, "#14a06f"]];
export function masteryColor(m) {
  for (let i = 1; i < STOPS.length; i++) {
    if (m <= STOPS[i][0]) {
      const a = STOPS[i - 1], b = STOPS[i];
      const t = (m - a[0]) / (b[0] - a[0] || 1);
      const q = h => [1, 3, 5].map(k => parseInt(h.slice(k, k + 2), 16));
      const x = q(a[1]), y = q(b[1]);
      const c = x.map((v, k) => Math.round(v * (1 - t) + y[k] * t));
      return `rgb(${c[0]},${c[1]},${c[2]})`;
    }
  }
  return "#14a06f";
}

export function typeTag(type) {
  return `<span class="tag ${type}">${{ new: "新学", prac: "强化", rev: "复盘" }[type] || "任务"}</span>`;
}

export function qualityLabel(x) {
  if (x >= 0.8) return { text: "熟练", tone: "ok" };
  if (x >= 0.5) return { text: "一般", tone: "" };
  return { text: "不会", tone: "warn" };
}

/* 雷达图（四科掌握度） */
export function radarSVG(vals, labels) {
  const cx = 118, cy = 112, R = 80, n = vals.length;
  const pt = (i, r) => {
    const a = -Math.PI / 2 + i * 2 * Math.PI / n;
    return [cx + Math.cos(a) * r, cy + Math.sin(a) * r];
  };
  let grid = "";
  [0.25, 0.5, 0.75, 1].forEach(k => {
    const p = Array.from({ length: n }, (_, i) => pt(i, R * k).join(",")).join(" ");
    grid += `<polygon points="${p}" fill="none" stroke="#e7ecf6" stroke-width="1"/>`;
  });
  const shape = Array.from({ length: n }, (_, i) => pt(i, R * clamp(vals[i], .05, 1)).join(",")).join(" ");
  const dots = Array.from({ length: n }, (_, i) => {
    const [x, y] = pt(i, R * clamp(vals[i], .05, 1));
    return `<circle cx="${x}" cy="${y}" r="3.6" fill="#fff" stroke="#2b5ce6" stroke-width="2"/>`;
  }).join("");
  const labs = Array.from({ length: n }, (_, i) => {
    const [x, y] = pt(i, R + 22);
    return `<text x="${x}" y="${y}" font-size="11" fill="#7d8aa1" text-anchor="middle">${labels[i]}</text>`;
  }).join("");
  return `<svg viewBox="0 0 236 232" width="100%" height="228">${grid}
    <polygon points="${shape}" fill="rgba(43,92,230,.16)" stroke="#2b5ce6" stroke-width="2" stroke-linejoin="round"/>${dots}${labs}</svg>`;
}

/* 掌握度趋势折线图 */
export function lineChart(rows, today) {
  const W = 620, H = 190, PX = 34, PY = 22;
  const data = rows.length ? rows : [{ date: today, avg: 0 }];
  const n = data.length;
  const X = i => PX + (n === 1 ? (W - 2 * PX) / 2 : i * (W - 2 * PX) / (n - 1));
  const Y = v => H - PY - clamp(v, 0, 1) * (H - 2 * PY);
  const line = data.map((d, i) => `${i ? "L" : "M"}${X(i)},${Y(d.avg)}`).join(" ");
  const area = `${line} L${X(n - 1)},${H - PY} L${X(0)},${H - PY} Z`;
  const dots = data.map((d, i) =>
    `<circle cx="${X(i)}" cy="${Y(d.avg)}" r="3" fill="#fff" stroke="#2b5ce6" stroke-width="2"><title>${d.date} ${pct(d.avg)}%</title></circle>`
  ).join("");
  const step = Math.max(1, Math.ceil(n / 6));
  const labels = data.filter((d, i) => i % step === 0 || i === n - 1)
    .map(d => `<text x="${X(data.indexOf(d))}" y="${H - 6}" font-size="9.5" fill="#94a1b6" text-anchor="middle">${d.date.slice(5)}</text>`).join("");
  const grid = [0, .25, .5, .75, 1].map(v => `<line x1="${PX}" y1="${Y(v)}" x2="${W - 10}" y2="${Y(v)}" stroke="#f0f4fb"/>
    <text x="${PX - 8}" y="${Y(v) + 3}" font-size="9" fill="#b6c0d0" text-anchor="end">${pct(v)}</text>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}">${grid}
    <path d="${area}" fill="rgba(43,92,230,.08)"/>
    <path d="${line}" fill="none" stroke="#2b5ce6" stroke-width="2.2" stroke-linejoin="round"/>${dots}${labels}</svg>`;
}
