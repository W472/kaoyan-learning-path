/* 概览看板 */
import { bar, esc, masteryColor, mmdd, pct, typeTag, weekName } from "../utils.js";

export function dashboardView(d) {
  const items = d.todayItems || [];
  const kpi = d.kpi;
  const left = d.examLeft;
  const phase = d.phase;
  const alerts = d.alerts || [];
  const comp = kpi.completion;
  const practiced = kpi.practiced;

  const subRows = d.subjects.map(s => `
    <div style="padding:11px 0;border-bottom:1px dashed #eef2f9">
      <div class="between" style="margin-bottom:6px">
        <span style="font-size:12.5px"><i style="display:inline-block;width:7px;height:7px;border-radius:2px;background:${s.color};margin-right:7px"></i><b style="font-weight:600">${esc(s.name)}</b></span>
        <span class="tiny mono" style="color:${masteryColor(s.mastery)};font-weight:600">${pct(s.mastery)}%</span>
      </div>
      ${bar(s.mastery, s.color)}
      <div class="tiny muted" style="margin-top:5px"><span>已练 ${s.practiced} / ${s.total} 个知识点</span></div>
    </div>`).join("");

  const preview = items.length
    ? items.slice(0, 5).map(it => `
        <div class="plan-item" style="cursor:pointer" onclick="App.go('tasks')">
          <span class="idx">${it.done ? "✓" : ""}</span>
          <span class="pn">${esc(it.name)}</span>
          ${typeTag(it.type)}
          <span class="pm">${it.minutes}′</span>
        </div>`).join("")
    : `<div class="empty">今天还没有排入任务<br><button class="btn primary sm" style="margin-top:12px" onclick="App.go('plan')">去生成学习路径</button></div>`;

  const recentCards = (d.recent7 || []).map(r => {
    const v = r.value === null ? 0 : r.value;
    return `<div style="flex:1;display:flex;flex-direction:column;gap:6px;align-items:center;justify-content:flex-end;height:100%">
      <span class="tiny mono" style="color:${v >= .8 ? "var(--ok)" : v > 0 ? "var(--warn)" : "var(--muted)"}">${r.value === null ? "-" : pct(v) + "%"}</span>
      <div style="width:100%;max-width:34px;height:${Math.max(4, v * 78)}px;border-radius:6px 6px 3px 3px;background:${v >= .8 ? "linear-gradient(180deg,#5b8cff,#2b5ce6)" : v > 0 ? "#cfdcf3" : "#eef2f9"}"></div>
      <span class="tiny muted">${weekName(r.date)}</span>
    </div>`;
  }).join("");

  const cal = d.calendar || { cells: [], weeks: 16, activeDays: 0, totalMinutes: 0 };
  const calCols = [];
  for (let i = 0; i < cal.cells.length; i += 7) calCols.push(cal.cells.slice(i, i + 7));
  const heatCell = c => c
    ? `<i class="heat-cell lv${c.level}" title="${c.date} · ${c.minutes} 分钟${c.completion === null || c.completion === undefined ? "" : " · 完成率 " + pct(c.completion) + "%"}"></i>`
    : `<i class="heat-cell lv0" style="visibility:hidden"></i>`;
  const heatCard = `
    <div class="card" style="margin-top:16px">
      <div class="card-h"><h3>学习热力图</h3><span class="hint">近 ${cal.weeks} 周每日投入，悬停查看明细</span>
        <div class="right"><span class="chip grey">${cal.activeDays} 天活跃</span><span class="chip">累计 ${Math.round(cal.totalMinutes / 60)} 小时</span></div></div>
      <div style="padding:16px 20px 14px">
        <div class="heat">
          <div class="heat-grid">
            ${calCols.map(col => `<div class="heat-col">${Array.from({ length: 7 }, (_, j) => heatCell(col[j])).join("")}</div>`).join("")}
          </div>
          <div class="heat-legend">
            <span class="tiny muted">少</span>
            ${[0, 1, 2, 3, 4].map(l => `<i class="heat-cell lv${l}"></i>`).join("")}
            <span class="tiny muted">多</span>
            <span class="tiny muted" style="margin-left:auto">每天完成打卡或练习即计入 · 数据随看板刷新</span>
          </div>
        </div>
      </div>
    </div>`;

  return `
  <div class="grid g4">
    <div class="card kpi brand">
      <div class="lab"><span>距初试</span></div>
      <div class="val">${left}<em>天</em></div>
      <div class="foot">${d.profile.examDate} · ${phase.key}</div>
    </div>
    <div class="card kpi">
      <div class="lab"><span>今日任务</span></div>
      <div class="val">${kpi.done}<em>/ ${items.length} 项</em></div>
      <div class="foot"><span>${items.length ? "完成率 " + pct(comp) + "%" : "尚未生成计划"}</span></div>
    </div>
    <div class="card kpi">
      <div class="lab"><span>整体掌握度</span></div>
      <div class="val">${pct(kpi.avgMastery)}<em>%</em></div>
      <div class="foot"><span>目标 ${pct(kpi.targetMastery)}% · 已练 ${practiced} 个知识点</span></div>
    </div>
    <div class="card kpi">
      <div class="lab"><span>连续打卡</span></div>
      <div class="val">${kpi.streak}<em>天</em></div>
      <div class="foot"><span>${kpi.streak >= 3 ? "节奏稳定，保持住" : "从今天重新开始计数"}</span></div>
    </div>
  </div>

  <div class="grid g-2-1" style="margin-top:16px">
    <div class="card">
      <div class="card-h"><h3>今日任务</h3><span class="hint">${mmdd(d.today)} ${weekName(d.today)}</span>
        <div class="right"><button class="btn sm" onclick="App.go('tasks')">去打卡</button></div></div>
      <div>${preview}</div>
      ${items.length > 5 ? `<div style="padding:10px 14px;border-top:1px solid var(--line)"><button class="btn sm ghost" onclick="App.go('tasks')">还有 ${items.length - 5} 项</button></div>` : ""}
    </div>
    <div class="stack">
      <div class="card">
        <div class="card-h"><h3>科目掌握度</h3><span class="hint">难度加权 + 遗忘衰减</span></div>
        <div style="padding:6px 18px 14px">${subRows}</div>
      </div>
      <div class="card">
        <div class="card-h"><h3>预警</h3><div class="right">${alerts.length ? `<span class="chip warn">${alerts.length} 项</span>` : `<span class="chip ok">正常</span>`}</div></div>
        <div style="padding:12px 18px 16px">
          ${alerts.length
            ? alerts.map(a => `<div class="row" style="align-items:flex-start;padding:6px 0"><span class="chip warn">${esc(a.key)}</span><span class="tiny" style="flex:1">${esc(a.text)}</span></div>`).join("")
            : `<div class="tiny muted"><span>画像与计划一致，暂无异常。持续打卡可让掌握度估计更准确。</span></div>`}
          ${alerts.length ? `<button class="btn sm" style="margin-top:10px" onclick="App.doReplan()">立即重规划</button>` : ""}
        </div>
      </div>
    </div>
  </div>

  <div class="grid g2" style="margin-top:16px">
    <div class="card">
      <div class="card-h"><h3>近 7 日完成率</h3><span class="hint">80% 以上计入连续打卡</span></div>
      <div style="padding:18px 20px 20px;display:flex;gap:10px;align-items:flex-end;height:150px">
        ${recentCards || `<div class="empty" style="width:100%;align-self:center">完成今天的打卡后，这里会显示近 7 日的执行曲线</div>`}
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>备考阶段</h3><span class="hint">${phase.note}</span></div>
      <div style="padding:20px">
        <div style="display:flex;gap:8px">
          ${["基础期", "强化期", "冲刺期"].map((t, i) => `<div style="flex:1">
            <div style="height:8px;border-radius:99px;background:${i <= phase.index ? "linear-gradient(90deg,#5b8cff,#2b5ce6)" : "#eef2f9"}"></div>
            <div class="tiny" style="margin-top:8px;color:${i === phase.index ? "var(--brand)" : "var(--muted)"};font-weight:${i === phase.index ? 600 : 400}">${t}</div>
          </div>`).join("")}
        </div>
        <hr class="sep">
        <div class="kv"><span>每日可用时长</span><b>${(d.profile.dailyMin / 60).toFixed(1)} 小时</b></div>
        <div class="kv"><span>知识图谱规模</span><b>${d.graphStats.subjects} 科目 · ${d.graphStats.chapters} 章节 · ${d.graphStats.nodes} 知识点 · ${d.graphStats.types || 0} 类题型</b></div>
        <div class="kv"><span>先修依赖边</span><b>${d.graphStats.edges} 条</b></div>
        <div class="kv"><span>目标掌握度</span><b>${pct(kpi.targetMastery)}%</b></div>
      </div>
    </div>
  </div>
  ${heatCard}`;
}
