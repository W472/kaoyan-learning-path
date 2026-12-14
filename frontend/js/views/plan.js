/* 路径规划：参数面板 + 按日排程 */
import { bar, esc, mmdd, pct, typeTag, weekName } from "../utils.js";

export function planView(profile, plan, planDays) {
  const p = profile;
  const weights = p.weights || { gap: .4, freq: .28, fit: .2, pre: .12 };
  const wsum = weights.gap + weights.freq + weights.fit + weights.pre;

  const weightSlider = (key, label) => `
    <div class="slider-row" style="margin-bottom:11px">
      <span class="tiny muted">${label}</span>
      <input type="range" min="0" max="1" step="0.02" value="${weights[key]}" oninput="App.setP('weights.${key}',this.value,1,'lab-weights.${key}')">
      <b class="tiny mono" id="lab-weights.${key}">${Math.round(weights[key] / wsum * 100)}%</b>
    </div>`;

  let planHtml = `<div class="empty">还没有生成学习路径<br><button class="btn primary sm" style="margin-top:12px" onclick="App.genPlan()">根据当前画像生成</button></div>`;
  if (plan) {
    const shown = Math.min(planDays, plan.days.length);
    planHtml = plan.days.slice(0, shown).map((day, i) => {
      if (!day.items.length) {
        return `<div class="plan-day" style="opacity:.75"><div class="dh"><b>${mmdd(day.date)}</b><span class="tiny muted">${weekName(day.date)}</span>
          <span class="sum">${day.sprint ? "真题冲刺日（套卷 / 错题复盘）" : "休息 / 机动日"}</span></div></div>`;
      }
      return `<div class="plan-day">
        <div class="dh"><b>${i === 0 ? "今天 · " : ""}${mmdd(day.date)}</b><span class="tiny muted">${weekName(day.date)}</span>
          ${i === 0 ? `<span class="chip">第 1 天</span>` : ""}
          <span class="sum">${day.items.length} 项 · ${Math.round(day.load / 60 * 10) / 10} 小时</span></div>
        ${day.items.map((it, k) => `
          <div class="plan-item" style="cursor:pointer" onclick="App.explain('${day.date}','${it.kpId}')">
            <span class="idx">${k + 1}</span>
            <span class="pn" title="${esc(it.name)}">${esc(it.name)}</span>
            <span class="tiny muted" style="white-space:nowrap">${esc(it.subjectName)} · 掌握 ${pct(it.mastery)}%</span>
            ${typeTag(it.type)}
            <span class="pm">${it.minutes}′</span>
          </div>`).join("")}
      </div>`;
    }).join("");
    if (shown < plan.days.length) {
      planHtml += `<div style="text-align:center;padding:14px"><button class="btn sm" onclick="App.moreDays()">显示更多（共 ${plan.days.length} 天）</button></div>`;
    }
  }

  const overview = plan ? `
    <div style="padding:14px 20px">
      <div class="grid g4" style="gap:10px">
        <div><div class="tiny muted">窗口任务</div><div class="mono" style="font-size:18px;font-weight:700">${plan.totalItems}</div></div>
        <div><div class="tiny muted">覆盖知识点</div><div class="mono" style="font-size:18px;font-weight:700">${plan.covered}</div></div>
        <div><div class="tiny muted">总投入</div><div class="mono" style="font-size:18px;font-weight:700">${Math.round(plan.totalMin / 60)}<span class="tiny"> h</span></div></div>
        <div><div class="tiny muted">真题 / 机动日</div><div class="mono" style="font-size:18px;font-weight:700">${plan.sprintDays}<span class="tiny"> 天</span></div></div>
      </div>
      <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">
        <span class="chip grey">窗口 ${plan.horizon} 天（滚动）</span>
        <span class="chip grey">容量利用 ${pct(plan.utilization || 0)}%</span>
        <span class="chip grey">节点覆盖 ${pct(plan.coverageRate || 0)}%</span>
        ${plan.left
          ? `<span class="chip warn">仍有 ${plan.left} 个知识点未达 ${pct(plan.targetMastery)}%，下个窗口继续</span>`
          : `<span class="chip ok">本轮全部知识点已达目标掌握度</span>`}
      </div>
    </div>` : "";
  const linkage = plan?.linkage || [];
  const linkageHtml = linkage.length ? `
    <div class="card" style="margin-top:12px">
      <div class="card-h"><h3>画像 → 计划衔接</h3><span class="hint">缺口越大，投入越多</span></div>
      <div style="padding:12px 18px 16px">
        ${linkage.map(l => `<div style="padding:7px 0">
          <div class="between">
            <span class="tiny"><i style="display:inline-block;width:7px;height:7px;border-radius:2px;background:${l.color};margin-right:6px"></i>${esc(l.name)}
              <span class="muted">掌握 ${pct(l.mastery)}% · 置信 ${pct(l.confidence)}%</span></span>
            <span class="tiny mono">计划占比 ${pct(l.share)}% · ${l.plannedMin}′</span>
          </div>
          <div style="margin-top:5px">${bar(l.mastery, l.color)}</div>
          <div class="tiny muted" style="margin-top:3px">覆盖 ${l.covered}/${l.total} 个知识点</div>
        </div>`).join("")}
        <p class="tiny muted" style="line-height:1.7">计划时长按「掌握缺口 × 考频 × 先修就绪」分配；低置信知识点会获得诊断探索权重，优先通过练习补齐画像证据。</p>
      </div>
    </div>` : "";

  return `
  <div class="grid g-1-2">
    <div class="stack">
      <div class="card">
        <div class="card-h"><h3>规划参数</h3></div>
        <div style="padding:16px 18px">
          <div class="between" style="margin-bottom:8px"><span class="tiny muted">每日可用时长</span><b class="tiny" id="lab2-dailyMin">${(p.dailyMin / 60).toFixed(1)} 小时</b></div>
          <input type="range" min="120" max="600" step="30" value="${p.dailyMin}" oninput="App.setP('dailyMin',this.value,1,'lab2-dailyMin')">
          <div class="between" style="margin:14px 0 8px"><span class="tiny muted">目标掌握度</span><b class="tiny" id="lab2-targetMastery">${pct(p.targetMastery)}%</b></div>
          <input type="range" min="0.6" max="0.95" step="0.01" value="${p.targetMastery}" oninput="App.setP('targetMastery',this.value,1,'lab2-targetMastery')">
          <div class="between" style="margin:14px 0 8px"><span class="tiny muted">单科单日占比上限</span><b class="tiny" id="lab2-subjectCap">${p.subjectCap}%</b></div>
          <input type="range" min="40" max="80" step="5" value="${p.subjectCap}" oninput="App.setP('subjectCap',this.value,1,'lab2-subjectCap')">
          <div class="between" style="margin:14px 0 8px"><span class="tiny muted">规划窗口（滚动周期）</span><b class="tiny" id="lab2-horizon">${p.horizon} 天</b></div>
          <input type="range" min="30" max="120" step="15" value="${p.horizon}" oninput="App.setP('horizon',this.value,1,'lab2-horizon')">
          <p class="tiny muted" style="margin-top:6px">长周期不一次性铺满：按窗口滚动生成，窗口结束或触发条件满足时基于最新掌握度重排。</p>
          <hr class="sep">
          <div class="tiny" style="font-weight:600;margin-bottom:10px">优先级权重</div>
          ${weightSlider("gap", "掌握缺口")}
          ${weightSlider("freq", "考频权重")}
          ${weightSlider("fit", "难度匹配")}
          ${weightSlider("pre", "先修就绪")}
          <p class="tiny muted" style="margin-top:4px;line-height:1.7">得分 S = Σ wᵢ·fᵢ 归一化后排序，先修未就绪的知识点不参与本轮候选。</p>
          <button class="btn primary block" style="margin-top:14px" onclick="App.genPlan()">${plan ? "重新生成路径" : "生成学习路径"}</button>
          ${plan ? `<button class="btn block" style="margin-top:8px" onclick="App.doReplan()">按当前进度重规划</button>` : ""}
        </div>
      </div>
      <div class="card">
        <div class="card-h"><h3>算法口径</h3></div>
        <div style="padding:10px 18px 16px" class="tiny muted">
          <div class="kv"><span>掌握度</span><b>难度加权基线 ＋ BKT 时序融合</b></div>
          <div class="kv"><span>冷启动</span><b>先验 κ=1.4 ＋ 诊断探索权重</b></div>
          <div class="kv"><span>遗忘衰减</span><b>τ = 0.0045 / 天</b></div>
          <div class="kv"><span>序列求解</span><b>先修拓扑 ＋ 两步前瞻 beam search</b></div>
          <div class="kv"><span>任务时长</span><b>20–60 分钟（按难度与阶段）</b></div>
          <div class="kv"><span>约束</span><b>先修拓扑 · 日上限 · 科目均衡</b></div>
          <div class="kv"><span>重规划</span><b>保留 2–5 天 · 幅度 ≤35% · &lt;5% 维持原计划</b></div>
        </div>
      </div>
    </div>

    <div class="stack">
      <div class="card">
        <div class="card-h"><h3>计划概览</h3><span class="hint">${plan ? "生成于 " + plan.at : "未生成"}</span>
          ${plan ? `<div class="right">
            <button class="btn sm" onclick="App.exportPlan('ics')" title="导入手机日历">导出 ICS</button>
            <button class="btn sm" onclick="App.exportPlan('md')" title="打印 / 分享清单">导出 Markdown</button>
            <span class="chip">${plan.days.length} 个学习日</span><span class="chip ok">${plan.totalItems} 项任务</span></div>` : ""}</div>
        ${overview}
      </div>
      ${linkageHtml}
      <div class="stack" style="gap:10px">${planHtml}</div>
    </div>
  </div>`;
}
