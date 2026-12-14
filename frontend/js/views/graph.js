/* 知识图谱：科目 → 章节 → 知识点 → 题型（含先修箭头与掌握度） */
import { bar, esc, masteryColor, pct } from "../utils.js";

export function graphView(d, sid) {
  const sub = d.subjects.find(s => s.id === sid) || d.subjects[0];
  if (!sub) return `<div class="empty">知识图谱尚未初始化</div>`;

  const NW = 178, NH = 60, GX = 14, ROW_H = 118, LAB_H = 22, LEFT = 4, TOP = 10;
  const pos = {};
  let maxCol = 1;
  sub.chapters.forEach((ch, ci) => {
    ch.kps.forEach((kp, ki) => {
      pos[kp.id] = { x: LEFT + ki * (NW + GX), y: TOP + ci * ROW_H + LAB_H };
    });
    maxCol = Math.max(maxCol, ch.kps.length);
  });
  const W = LEFT + maxCol * (NW + GX) + 6;
  const H = TOP + sub.chapters.length * ROW_H + 16;

  const edges = [];
  sub.chapters.forEach(ch => {
    ch.kps.forEach(kp => {
      const a = pos[kp.id];
      (kp.pre || []).forEach(pid => {
        const b = pos[pid];
        if (!b || !a) return;
        let path;
        if (Math.abs(a.y - b.y) < 2) {
          path = `M${b.x + NW},${b.y + NH / 2} L${a.x - 2},${a.y + NH / 2}`;
        } else if (a.y > b.y) {
          const y1 = b.y + NH, y2 = a.y - 2;
          path = `M${b.x + NW / 2},${y1} C${b.x + NW / 2},${y1 + 26} ${a.x + NW / 2},${y2 - 26} ${a.x + NW / 2},${y2}`;
        } else {
          path = `M${b.x + NW},${b.y + NH / 2} C${b.x + NW + 24},${b.y + NH / 2} ${a.x + NW / 2},${a.y - 10} ${a.x + NW / 2},${a.y}`;
        }
        edges.push(`<path d="${path}" fill="none" stroke="#dbe4f3" stroke-width="1.2" marker-end="url(#arw)"/>`);
      });
    });
  });

  const nodes = sub.chapters.map((ch, ci) => {
    const label = `<text class="kg-chap-lab" x="${LEFT}" y="${TOP + ci * ROW_H + 14}">${ci + 1}. ${esc(ch.name)}</text>
      <line x1="${LEFT}" y1="${TOP + ci * ROW_H + LAB_H - 5}" x2="${W - 10}" y2="${TOP + ci * ROW_H + LAB_H - 5}" stroke="#f0f4fb"/>`;
    const cards = ch.kps.map(kp => {
      const p = pos[kp.id];
      const color = masteryColor(kp.mastery);
      const name = kp.name.length > 13 ? kp.name.slice(0, 12) + "…" : kp.name;
      return `<g class="kg-node" onclick="App.node('${kp.id}')">
        <title>${esc(kp.name)}｜掌握 ${pct(kp.mastery)}%｜难度 ${kp.difficulty}｜考频 ${kp.frequency}｜题型 ${esc((kp.types || []).join(" / "))}</title>
        <rect x="${p.x}" y="${p.y}" width="${NW}" height="${NH}" rx="10" fill="#fff" stroke="#e7ecf6" stroke-width="1.2"/>
        <rect x="${p.x}" y="${p.y}" width="3.5" height="${NH}" rx="2" fill="${color}"/>
        <text x="${p.x + 14}" y="${p.y + 23}" font-size="12" fill="#16233f" font-weight="500">${esc(name)}</text>
        <text x="${p.x + 14}" y="${p.y + 41}" font-size="9.5" fill="#94a1b6">难度 ${kp.difficulty.toFixed(2)} · 考频 ${kp.frequency.toFixed(2)}</text>
        <text x="${p.x + NW - 12}" y="${p.y + 41}" font-size="10.5" fill="${color}" text-anchor="end" font-weight="600">${pct(kp.mastery)}%</text>
        <rect x="${p.x + 14}" y="${p.y + 46}" width="${NW - 28}" height="3.5" rx="2" fill="#f0f4fb"/>
        <rect x="${p.x + 14}" y="${p.y + 46}" width="${(NW - 28) * Math.min(1, Math.max(0, kp.mastery))}" height="3.5" rx="2" fill="${color}"/>
      </g>`;
    }).join("");
    return label + cards;
  }).join("");

  const mastered = sub.chapters.reduce(
    (acc, ch) => acc + ch.kps.filter(kp => kp.mastery >= 0.7).length, 0,
  );
  const nodeCount = sub.chapters.reduce((acc, ch) => acc + ch.kps.length, 0);

  return `
  <div class="card">
    <div class="card-h" style="flex-wrap:wrap">
      <div class="seg">${d.subjects.map(s => `<button class="${s.id === sub.id ? "on" : ""}" onclick="App.graph('${s.id}')">${esc(s.name)}</button>`).join("")}</div>
      <div class="right">
        <span class="chip grey">章节 ${sub.chapters.length}</span>
        <span class="chip grey">知识点 ${nodeCount}</span>
        <span class="chip grey">题型 ${d.stats?.types || "—"}</span>
        <span class="chip ok">已达 ${mastered}</span>
      </div>
    </div>
    <div class="legend" style="padding:12px 20px 0">
      <span class="tiny muted">掌握度：</span>
      <span><i style="background:#e05555"></i>＜35%</span>
      <span><i style="background:#e2833d"></i>35–55%</span>
      <span><i style="background:#cfae33"></i>55–70%</span>
      <span><i style="background:#2b9bd6"></i>70–85%</span>
      <span><i style="background:#14a06f"></i>≥85%</span>
      <span class="tiny muted" style="margin-left:auto">箭头为先修依赖，点击卡片查看四级结构与练习入口</span>
    </div>
    <div class="kg-wrap">
      <svg class="kg-svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
        <defs><marker id="arw" viewBox="0 0 8 8" refX="6" refY="3" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0,0 L6,3 L0,6 z" fill="#c3d0e6"/></marker></defs>
        ${edges.join("")}${nodes}
      </svg>
    </div>
  </div>
  <div class="grid g4" style="margin-top:16px">
    ${d.subjects.map(s => `<div class="card pad" style="cursor:pointer" onclick="App.graph('${s.id}')">
      <div class="between"><b style="font-size:13px">${esc(s.name)}</b><span class="tiny mono" style="color:${masteryColor(s.mastery)};font-weight:600">${pct(s.mastery)}%</span></div>
      <div style="margin:8px 0 6px">${bar(s.mastery, s.color)}</div>
      <div class="tiny muted"><span>${s.chapters.reduce((a, c) => a + c.kps.length, 0)} 个知识点 · ${s.groups.length} 个模块</span></div>
    </div>`).join("")}
  </div>`;
}
