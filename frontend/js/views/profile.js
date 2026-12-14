/* 学习画像：基础属性 / 能力属性 / 行为属性 */
import { bar, esc, pct, radarSVG, WEEK } from "../utils.js";

export function profileView(d) {
  const p = d.profile;
  const avg = d.overall.avgMastery;
  const target = d.overall.targetMastery;
  const dims = d.dimensions || {};
  const basic = dims.basic || {
    examLeft: d.examLeft, dailyMin: p.dailyMin,
    weeklyMinutes: p.dailyMin * 6, phase: d.phase.key,
  };
  const abilityScore = dims.ability?.score ?? d.overall.chainProgress ?? 0;
  const behavior = d.behavior || {};
  const behaviorScore = dims.behavior?.score ?? behavior.score ?? 0;
  const recent14 = behavior.recent14 || [];
  const miniBars = recent14.map(day => {
    const value = day.value === null ? 0 : Math.round(day.value * 100);
    return `<i style="height:${Math.max(3, value * 0.32)}px" title="${day.date} · ${day.value === null ? "无记录" : value + "%"}"></i>`;
  }).join("");

  const tags = (d.tags || []).map(t => `<span class="chip ${t.c}">${esc(t.t)}</span>`).join("");
  const subjectRows = (d.subjects || []).map(s => `
    <tr>
      <td><span style="display:inline-block;width:7px;height:7px;border-radius:2px;background:${s.color};margin-right:7px"></span><b style="font-weight:600">${esc(s.name)}</b></td>
      <td style="width:150px"><div class="row"><span style="flex:1">${bar(s.mastery, s.color)}</span><span class="mono tiny" style="width:34px;text-align:right">${pct(s.mastery)}%</span></div></td>
      <td class="mono">${s.ktMastery === null || s.ktMastery === undefined ? "—" : pct(s.ktMastery) + "%"}</td>
      <td class="mono">${s.accuracy === null ? "—" : pct(s.accuracy) + "%"}</td>
      <td class="mono">${s.speed === null ? "—" : s.speed.toFixed(1) + " 分/题"}</td>
      <td class="mono" style="white-space:nowrap">${s.practiced} / ${s.total}</td>
      <td>${(s.groups || []).map(g => `<span class="chip grey" style="margin:2px 4px 2px 0">${esc(g)}</span>`).join("")}</td>
    </tr>`).join("");

  const baselineRows = (d.subjects || []).map(s => {
    const value = p.baseline?.[s.id] ?? s.base ?? 45;
    return `<div class="slider-row" style="margin-bottom:12px">
      <span class="tiny muted">${esc(s.name)}</span>
      <input type="range" min="10" max="90" step="1" value="${value}" oninput="App.setP('baseline.${s.id}',this.value,1,'lab-baseline.${s.id}')">
      <b class="tiny mono" id="lab-baseline.${s.id}">${value}</b>
    </div>`;
  }).join("");

  const modulePanels = (d.subjects || []).map((s, si) => {
    const modules = s.modules || [];
    return `
    <details class="module-group" ${si === 0 ? "open" : ""}>
      <summary>
        <span><i style="background:${s.color}"></i>${esc(s.name)}</span>
        <span class="tiny muted">${modules.length} 个模块 · 掌握 ${pct(s.mastery)}%</span>
      </summary>
      <div class="module-grid">
        ${modules.map(m => `<div class="module-row">
          <div class="between"><span class="module-name">${esc(m.name)}</span><b class="tiny mono">${pct(m.mastery)}%</b></div>
          <div style="margin:6px 0 5px">${bar(m.mastery, s.color)}</div>
          <div class="module-meta">
            <span>${m.chapters} 章 · 已练 ${m.practiced}/${m.total}</span>
            <span>正确率 ${m.accuracy === null ? "—" : pct(m.accuracy) + "%"}</span>
            <span>速度 ${m.speed === null ? "—" : m.speed.toFixed(1) + " 分/题"}</span>
            <span>KT ${m.kt === null || m.kt === undefined ? "—" : pct(m.kt) + "%"}</span>
          </div>
        </div>`).join("")}
      </div>
    </details>`;
  }).join("");

  return `
  <div class="dim-strip">
    <div class="dim-card">
      <span>基础属性</span>
      <b>距初试 ${basic.examLeft} 天</b>
      <em>每日 ${(basic.dailyMin / 60).toFixed(1)}h · 周 ${(basic.weeklyMinutes / 60).toFixed(1)}h · ${esc(basic.phase)}</em>
    </div>
    <div class="dim-card">
      <span>能力属性</span>
      <b>目标达成度 ${pct(abilityScore)}%</b>
      <em>四科平均掌握 ${pct(avg)}% · 目标 ${pct(target)}% · 估计置信 ${pct(dims.ability?.confidence ?? 0)}%</em>
      <div class="dim-track"><i style="width:${Math.min(100, abilityScore * 100)}%"></i></div>
    </div>
    <div class="dim-card">
      <span>行为属性</span>
      <b>执行综合分 ${pct(behaviorScore)}%</b>
      <em>连续 ${behavior.streak || 0} 天 · 一致性 ${pct(behavior.consistency || 0)}%</em>
      <div class="dim-track"><i style="width:${Math.min(100, behaviorScore * 100)}%"></i></div>
    </div>
  </div>
  <div class="grid g-1-2">
    <div class="stack">
      <div class="card">
        <div class="card-h"><h3>画像标签</h3><span class="hint">由画像数据自动生成</span></div>
        <div style="padding:14px 18px">
          <div style="display:flex;gap:6px;flex-wrap:wrap">${tags}</div>
          <p class="tiny muted" style="margin-top:12px;line-height:1.8">当前处于<b style="color:var(--ink)">${esc(d.phase.key)}</b>，整体掌握度 ${pct(avg)}%，距目标 ${pct(target)}% 还差 ${Math.max(0, pct(target - avg))} 个百分点。系统会优先把时间投向「高缺口 × 高性价比」的知识点，并保证先修顺序。</p>
        </div>
      </div>
      <div class="card">
        <div class="card-h"><h3>能力雷达</h3><span class="hint">四科掌握度</span></div>
        <div style="padding:6px 10px 12px">${radarSVG((d.subjects || []).map(s => s.mastery), (d.subjects || []).map(s => s.short))}</div>
      </div>
      <div class="card">
        <div class="card-h"><h3>行为属性</h3><span class="hint">连续性 · 完成率 · 稳定性</span></div>
        <div style="padding:8px 18px 14px">
          <div class="kv"><span>行为综合分</span><b>${pct(behaviorScore)}%</b></div>
          <div class="kv"><span>连续打卡</span><b>${behavior.streak || 0} 天</b></div>
          <div class="kv"><span>平均日完成率</span><b>${behavior.avgCompletion ? pct(behavior.avgCompletion) + "%" : "—"}</b></div>
          <div class="kv"><span>执行一致性</span><b>${pct(behavior.consistency || 0)}%</b></div>
          <div class="kv"><span>活跃学习日</span><b>${behavior.activeDays || 0} 天</b></div>
          <div class="kv"><span>累计学习时长</span><b>${((behavior.totalMinutes || 0) / 60).toFixed(1)} 小时</b></div>
          <div class="kv"><span>累计练习次数</span><b>${behavior.totalPractices || 0} 次</b></div>
          <div class="mini-bars-label">最近 14 天完成率</div>
          <div class="mini-bars">${miniBars || `<span class="tiny muted">暂无记录</span>`}</div>
        </div>
      </div>
    </div>

    <div class="stack">
      <div class="card">
        <div class="card-h"><h3>基础属性</h3><span class="hint">决定时间预算与路径边界</span></div>
        <div style="padding:16px 20px">
          <div class="grid g2">
            <div class="field"><label>姓名</label><input class="input" value="${esc(p.name)}" onchange="App.setP('name',this.value)"></div>
            <div class="field"><label>目标院校</label><input class="input" value="${esc(p.school)}" onchange="App.setP('school',this.value)"></div>
            <div class="field"><label>报考专业</label><input class="input" value="${esc(p.major)}" onchange="App.setP('major',this.value)"></div>
            <div class="field"><label>初试日期</label><input type="date" class="input" value="${p.examDate}" onchange="App.setP('examDate',this.value)"></div>
          </div>
          <div class="field" style="margin-top:14px"><label>科目组合</label><input class="input" value="${esc(p.combo)}" onchange="App.setP('combo',this.value)"></div>
          <div class="grid g2" style="margin-top:16px">
            <div>
              <div class="between" style="margin-bottom:8px"><span class="tiny muted">每日可用时长</span><b class="tiny" id="lab-dailyMin">${(p.dailyMin / 60).toFixed(1)} 小时</b></div>
              <input type="range" min="120" max="600" step="30" value="${p.dailyMin}" oninput="App.setP('dailyMin',this.value,1,'lab-dailyMin')">
            </div>
            <div>
              <div class="between" style="margin-bottom:8px"><span class="tiny muted">目标掌握度</span><b class="tiny" id="lab-targetMastery">${pct(p.targetMastery)}%</b></div>
              <input type="range" min="0.6" max="0.95" step="0.01" value="${p.targetMastery}" oninput="App.setP('targetMastery',this.value,1,'lab-targetMastery')">
            </div>
          </div>
          <div class="field" style="margin-top:14px;max-width:220px"><label>每周休息日</label>
            <select class="input" onchange="App.setP('restDay',this.value,1)">
              ${WEEK.map((w, i) => `<option value="${i}" ${i === p.restDay ? "selected" : ""}>周${w}</option>`).join("")}
            </select>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-h"><h3>初始测评基线</h3><span class="hint">冷启动先验，随练习增量更新</span></div>
        <div style="padding:16px 20px">
          ${baselineRows}
          <div class="tiny muted" style="margin-top:6px">先验以等效题量 κ=1.4 参与难度加权基线；练习事件再经 BKT 知识追踪做时序校正，两者按事件量融合。</div>
        </div>
      </div>

      <div class="card">
        <div class="card-h"><h3>能力属性明细</h3><span class="hint">掌握度 / KT 校正 / 正确率 / 作答速度</span></div>
        <div class="scroll-x">
          <table>
            <thead><tr><th>科目</th><th>掌握度</th><th>KT 校正</th><th>正确率</th><th>作答速度</th><th>已练</th><th>模块</th></tr></thead>
            <tbody>${subjectRows}</tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-h"><h3>模块能力明细</h3><span class="hint">科目 › 章节模块 › 掌握度 / 正确率 / 速度</span></div>
        <div style="padding:10px 16px 16px">${modulePanels}</div>
      </div>
    </div>
  </div>`;
}
