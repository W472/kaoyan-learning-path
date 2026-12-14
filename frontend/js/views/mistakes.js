/* 错题本：自动收录的薄弱知识点与复盘闭环 */
import { bar, esc, masteryColor, mmdd, pct } from "../utils.js";

const SOURCE = { task: "打卡自评", graph: "即时练习", manual: "手动收录", demo: "演示数据" };

export function mistakesView(d, ui = {}) {
  const items = d.items || [];
  const s = d.summary || {
    open: 0, mastered: 0, weekNew: 0, total: 0, bySubject: {}, reasons: [],
  };
  const status = ui.status || "all";
  const subject = ui.subject || "";
  const filtered = items.filter(it =>
    (status === "all" || it.status === status) &&
    (!subject || it.subjectId === subject));

  const subjectMap = new Map();
  items.forEach(it => {
    if (!subjectMap.has(it.subjectId)) {
      subjectMap.set(it.subjectId, { id: it.subjectId, name: it.subjectName, color: it.color });
    }
  });
  const subjectList = [...subjectMap.values()];

  const seg = key => `<button class="${status === key ? "on" : ""}"
    onclick="App.setMistakeFilter('${key}','${subject}')">${{ all: "全部", open: "待复习", mastered: "已掌握" }[key]}</button>`;

  const subjectChips = subjectList.map(sub => `
    <button class="chip ${subject === sub.id ? "" : "grey"}" style="cursor:pointer"
      onclick="App.setMistakeFilter('${status}','${subject === sub.id ? "" : sub.id}')">
      ${esc(sub.name)}<b class="mono" style="margin-left:4px">${s.bySubject?.[sub.id] || 0}</b>
    </button>`).join("");

  const reasonCount = {};
  filtered.forEach(it => { reasonCount[it.reason] = (reasonCount[it.reason] || 0) + 1; });
  const maxReason = Math.max(1, ...Object.values(reasonCount));
  const reasonRows = Object.entries(reasonCount)
    .sort((a, b) => b[1] - a[1])
    .map(([reason, count]) => `
      <div style="padding:6px 0">
        <div class="between" style="margin-bottom:4px">
          <span class="tiny">${esc(reason)}</span><span class="tiny mono muted">${count} 条</span>
        </div>
        ${bar(count / maxReason, "linear-gradient(90deg,#f0b25a,#dd9526)")}
      </div>`).join("");

  const list = filtered.length
    ? filtered.map(it => `
      <div class="mk-item ${it.status}">
        <div class="mk-top">
          <span class="mk-dot" style="background:${esc(it.color)}"></span>
          <b class="mk-name">${esc(it.name)}</b>
          <span class="chip grey">${esc(it.subjectName)}</span>
          <span class="chip ${it.status === "open" ? "warn" : "ok"}">${it.status === "open" ? "待复习" : "已掌握"}</span>
          <span class="right tiny mono" style="color:${masteryColor(it.mastery)}">掌握 ${pct(it.mastery)}% · 置信 ${pct(it.confidence)}%</span>
        </div>
        <div class="mk-meta">
          <span>${esc(it.chapter)}</span>
          <span>错因：${esc(it.reason)}</span>
          <span>来源：${SOURCE[it.source] || esc(it.source)}</span>
          <span>收录 ${mmdd(it.createdAt)}${it.status === "open" ? ` · 已 ${it.daysOpen} 天` : ""}</span>
        </div>
        ${it.note ? `<div class="mk-note">${esc(it.note)}</div>` : ""}
        <div class="mk-acts">
          <button class="btn sm" onclick="App.reviewMistake('${it.kpId}')">复习</button>
          ${it.status === "open"
            ? `<button class="btn sm primary" onclick="App.setMistakeStatus(${it.id},'mastered')">标记掌握</button>`
            : `<button class="btn sm" onclick="App.setMistakeStatus(${it.id},'open')">重新打开</button>`}
          <button class="btn sm ghost" onclick="App.editMistake(${it.id})">笔记</button>
          <button class="btn sm ghost" onclick="App.deleteMistake(${it.id})">删除</button>
        </div>
      </div>`).join("")
    : `<div class="empty">暂无${status === "all" ? "" : status === "open" ? "待复习" : "已掌握"}错题<br>
       自评「不会」会自动收录，也可以在知识点详情中手动加入<br>
        <button class="btn primary sm" style="margin-top:12px" onclick="App.go('graph')">去图谱选知识点</button></div>`;

  return `
  <div class="grid g4">
    <div class="card kpi brand">
      <div class="lab"><span>待复习</span></div>
      <div class="val">${s.open}<em>条</em></div>
      <div class="foot">建议 48 小时内完成一轮复盘</div>
    </div>
    <div class="card kpi">
      <div class="lab"><span>已掌握</span></div>
      <div class="val">${s.mastered}<em>条</em></div>
      <div class="foot">标记掌握后在复盘中再做变式题</div>
    </div>
    <div class="card kpi">
      <div class="lab"><span>本周新增</span></div>
      <div class="val">${s.weekNew}<em>条</em></div>
      <div class="foot">连续新增过多时建议降低每日新学量</div>
    </div>
    <div class="card kpi">
      <div class="lab"><span>累计收录</span></div>
      <div class="val">${s.total}<em>条</em></div>
      <div class="foot">复盘完成率 ${s.total ? pct(s.mastered / s.total) : 0}%</div>
    </div>
  </div>

  <div class="grid g-2-1" style="margin-top:16px">
    <div class="card">
      <div class="card-h"><h3>错题清单</h3><span class="hint">按最近更新排序</span>
        <div class="right">
          <div class="seg">${seg("all")}${seg("open")}${seg("mastered")}</div>
        </div>
      </div>
      <div style="padding:12px 16px 0;display:flex;gap:6px;flex-wrap:wrap">${subjectChips}</div>
      <div class="mk-list" style="padding:12px 16px 16px">${list}</div>
    </div>

    <div class="stack">
      <div class="card">
        <div class="card-h"><h3>错因分布</h3><span class="hint">当前筛选</span></div>
        <div style="padding:12px 18px 14px">${reasonRows || `<div class="tiny muted">暂无数据</div>`}</div>
      </div>
      <div class="card">
        <div class="card-h"><h3>复盘闭环</h3></div>
        <div style="padding:12px 18px 16px" class="tiny muted">
          <div class="kv"><span>自动收录</span><b>自评「不会」/ 练习低分</b></div>
          <div class="kv"><span>去重规则</span><b>同一知识点仅保留一条待复习</b></div>
          <div class="kv"><span>撤销回滚</span><b>撤销打卡同步移除自动收录</b></div>
          <div class="kv"><span>掌握判定</span><b>复盘后手动标记，建议隔日复现</b></div>
          <p style="margin-top:10px;line-height:1.75">错题不是收藏夹：待复习条目会在下一次排程中获得更高的探索权重，复盘后再做一次变式题，才能稳定推高掌握度。</p>
          <button class="btn sm" style="margin-top:10px" onclick="App.doReplan()">按当前画像重规划</button>
        </div>
      </div>
    </div>
  </div>`;
}
