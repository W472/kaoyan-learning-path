/* 今日任务：打卡与执行统计 */
import { bar, esc, mmdd, pct, qualityLabel, typeTag, weekName } from "../utils.js";

export function tasksView(d) {
  const items = d.items || [];
  const completion = d.completion || 0;

  const list = items.length
    ? items.map(it => {
        const check = it.check;
        const quality = check ? qualityLabel(check.quality) : null;
        return `<div class="task ${check ? "done" : ""}">
          <div class="tick">${check ? "✓" : ""}</div>
          <div class="t-body">
            <div class="t-name">${esc(it.name)}
              ${typeTag(it.type)}
              <span class="chip grey" style="font-size:10.5px">${esc(it.subjectName)}</span></div>
            <div class="t-meta">
              <span>建议 ${it.minutes} 分钟</span>
              <span>掌握 ${pct(it.mastery)}%</span>
              <span>难度 ${it.difficulty.toFixed(2)} · 考频 ${it.frequency.toFixed(2)}</span>
              <span>题型 ${it.types.join(" / ")}</span>
            </div>
          </div>
          <div class="t-acts">
            ${check
              ? `<span class="chip ${quality.tone}">${quality.text}</span>
                 <button class="btn sm ghost" onclick="App.uncheck('${it.kpId}')">撤销</button>`
              : `<button class="btn sm" onclick="App.check('${it.kpId}',1,${it.minutes})">熟练</button>
                 <button class="btn sm" onclick="App.check('${it.kpId}',0.62,${it.minutes})">一般</button>
                 <button class="btn sm" onclick="App.check('${it.kpId}',0.15,${it.minutes})">不会</button>`}
          </div>
        </div>`;
      }).join("")
    : `<div class="empty">今天没有排任务，先去生成学习路径<br><button class="btn primary sm" style="margin-top:12px" onclick="App.go('plan')">路径规划</button></div>`;

  const triggers = d.triggers || {};
  const alertCount = (d.alerts || []).length;

  return `
  <div class="grid g-2-1">
    <div class="card">
      <div class="card-h"><h3>${mmdd(d.date)} ${weekName(d.date)}</h3>
        <span class="hint">自评三档会按难度加权更新掌握度</span>
        <div class="right"><span class="chip">${d.doneCount}/${items.length || 0}</span></div></div>
      <div style="padding:16px 20px;display:flex;flex-direction:column;gap:10px">${list}</div>
      ${items.length ? `<div style="padding:0 20px 18px">
        <div class="between" style="margin-bottom:8px"><span class="tiny muted">今日完成度</span><b class="tiny mono">${pct(completion)}%</b></div>
        ${bar(completion)}
        <button class="btn primary block" style="margin-top:14px" onclick="App.submitDay()">提交今日打卡</button>
      </div>` : ""}
    </div>

    <div class="stack">
      <div class="card">
        <div class="card-h"><h3>今日统计</h3></div>
        <div style="padding:8px 18px 14px">
          <div class="kv"><span>已完成</span><b>${d.doneCount} 项</b></div>
          <div class="kv"><span>累计用时</span><b>${d.doneMinutes} 分钟</b></div>
          <div class="kv"><span>计划用时</span><b>${d.planMinutes} 分钟</b></div>
          <div class="kv"><span>连续打卡</span><b>${d.streak} 天</b></div>
        </div>
      </div>
      <div class="card">
        <div class="card-h"><h3>重规划触发器</h3><div class="right">${alertCount ? `<span class="chip warn">${alertCount}</span>` : `<span class="chip ok">未触发</span>`}</div></div>
        <div style="padding:12px 18px 16px" class="tiny">
          <div class="kv"><span>连续两天完成率 &lt; 60%</span><b style="color:${triggers.execution ? "var(--warn)" : "var(--muted)"}">${triggers.execution ? "已触发" : "正常"}</b></div>
          <div class="kv"><span>今日任务未完成（&lt; 60%）</span><b style="color:${triggers.incomplete ? "var(--warn)" : "var(--muted)"}">${triggers.incomplete ? "已触发" : "正常"}</b></div>
          <div class="kv"><span>测评偏离（高估 ≥3 个）</span><b style="color:${triggers.deviation ? "var(--warn)" : "var(--muted)"}">${triggers.deviation ? "已触发" : "正常"}</b></div>
          <div class="kv"><span>时间预算不足</span><b style="color:${triggers.budget ? "var(--warn)" : "var(--muted)"}">${triggers.budget ? "已触发" : "正常"}</b></div>
          <div class="kv"><span>画像稀疏（冷启动）</span><b style="color:${triggers.cold ? "var(--warn)" : "var(--muted)"}">${triggers.cold ? "已触发" : "正常"}</b></div>
          ${alertCount
            ? `<button class="btn sm" style="margin-top:12px" onclick="App.doReplan()">执行重规划</button>`
            : `<p class="muted" style="margin-top:10px">满足任一条件时提示重规划：保留 2–5 天、目标幅度 ≤ 35%，变化低于 5% 时维持原计划。</p>`}
        </div>
      </div>
      <div class="card">
        <div class="card-h"><h3>自评口径</h3><span class="hint">三档即一次练习记录</span>
          <div class="right"><button class="btn sm ghost" onclick="App.go('mistakes')">错题本</button></div></div>
        <div style="padding:10px 18px 16px" class="tiny">
          <div class="kv"><span>熟练</span><b class="mono">x = 1.00</b></div>
          <div class="kv"><span>一般</span><b class="mono">x = 0.62</b></div>
          <div class="kv"><span>不会</span><b class="mono">x = 0.15</b></div>
          <div class="kv"><span>不会 → 错题本</span><b>自动收录，去重保留待复习</b></div>
          <p class="muted" style="margin-top:10px;line-height:1.75">自评按难度加权写入作答序列，M=(κp+Σwd·x)/(κ+Σwd)，κ=1.4、w=1.5d。撤销打卡会同时回滚该条练习事件与自动收录的错题。</p>
        </div>
      </div>
    </div>
  </div>`;
}
