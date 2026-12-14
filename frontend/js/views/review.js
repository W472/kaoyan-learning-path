/* 复盘与实验：趋势、策略对照、重规划日志与数据管理 */
import { bar, esc, lineChart, pct } from "../utils.js";

export function reviewView(d, sim) {
  const history = d.history || [];
  const trials = d.trials || { items: [], summary: {}, byGroup: [] };
  const trialSummary = trials.summary || {};
  const trialItems = trials.items || [];
  const trialGroups = trials.byGroup || [];
  const trialRows = trialItems.map(t => `<tr>
    <td><b style="font-weight:600">${esc(t.participant)}</b><div class="tiny muted">${esc(t.createdAt)}</div></td>
    <td class="mono">${esc(t.group)} / ${esc(t.version)}</td>
    <td class="mono">${t.satisfaction}/5</td>
    <td class="mono">${t.usability}/5</td>
    <td class="mono">${t.workload}/5</td>
    <td class="mono">${pct(t.completion)}%</td>
    <td class="mono">+${pct(t.masteryGain)}%</td>
    <td class="tiny muted" style="max-width:180px">${t.comment ? esc(t.comment) : "—"}</td>
    <td><button class="btn sm ghost" onclick="App.removeTrial(${t.id})">删除</button></td>
  </tr>`).join("");
  const trialGroupRows = trialGroups.map(g => `<tr>
    <td>${esc(g.group)} / ${esc(g.version)}</td>
    <td class="mono">${g.count}</td>
    <td class="mono">${g.satisfaction.toFixed(1)}</td>
    <td class="mono">${g.usability.toFixed(1)}</td>
    <td class="mono">${g.completion ? pct(g.completion) + "%" : "—"}</td>
    <td class="mono">+${pct(g.masteryGain)}%</td>
    <td class="mono">${pct(g.acceptance)}%</td>
  </tr>`).join("");
  const trialHtml = `
    <div class="trial-kpis">
      <div><span>试用人数</span><b>${trialSummary.count || 0}</b></div>
      <div><span>满意度</span><b>${(trialSummary.satisfaction || 0).toFixed(1)}<em>/5</em></b></div>
      <div><span>可用性</span><b>${(trialSummary.usability || 0).toFixed(1)}<em>/5</em></b></div>
      <div><span>负荷感</span><b>${(trialSummary.workload || 0).toFixed(1)}<em>/5</em></b></div>
      <div><span>平均完成率</span><b>${trialSummary.count ? pct(trialSummary.completion) : 0}<em>%</em></b></div>
      <div><span>掌握度提升</span><b>+${pct(trialSummary.masteryGain || 0)}<em>%</em></b></div>
      <div><span>综合接受度</span><b>${trialSummary.count ? pct(trialSummary.acceptance) : 0}<em>%</em></b></div>
    </div>
    ${trialGroups.length ? `<div class="scroll-x" style="padding:0 20px"><table><thead><tr><th>小组 / 版本</th><th>人数</th><th>满意度</th><th>可用性</th><th>完成率</th><th>掌握提升</th><th>接受度</th></tr></thead><tbody>${trialGroupRows}</tbody></table></div>` : ""}
    ${trialItems.length ? `<div class="scroll-x" style="padding:0 20px"><table><thead><tr><th>参与者</th><th>小组 / 版本</th><th>满意度</th><th>可用性</th><th>负荷感</th><th>完成率</th><th>掌握提升</th><th>意见</th><th></th></tr></thead><tbody>${trialRows}</tbody></table></div>` : `<div class="empty">还没有小组试用记录<br><button class="btn primary sm" style="margin-top:12px" onclick="App.openTrial()">录入第一条反馈</button></div>`}
    <p class="tiny muted" style="padding:10px 20px 16px">建议 5–8 人小组、A/B 两版对照：A 组按本系统路径执行，B 组按传统章节顺序。重点看接受度、负荷感、平均完成率与掌握度提升，而不只看单一满意度。</p>`;
  const simHtml = sim ? `
    <table>
      <thead><tr><th>策略</th><th>知识点覆盖率</th><th>计划完成率</th><th>掌握度提升</th><th>阶段性达标率（≥60%）</th><th>平均掌握度</th><th>考频加权</th><th>45% 达标用时</th></tr></thead>
      <tbody>${sim.rows.map(r => `<tr>
        <td><span style="display:inline-block;width:7px;height:7px;border-radius:2px;background:${r.tone};margin-right:7px"></span>${esc(r.name)}</td>
        <td style="width:150px"><div class="row"><span style="flex:1">${bar(r.kpcov, r.tone)}</span><span class="mono tiny" style="width:38px;text-align:right">${pct(r.kpcov)}%</span></div></td>
        <td class="mono">${pct(r.completion)}%</td>
        <td class="mono" style="color:${r.gain >= 0 ? "var(--ok)" : "var(--bad)"}">${r.gain >= 0 ? "+" : ""}${pct(r.gain)}%</td>
        <td class="mono">${pct(r.cover)}%</td>
        <td class="mono">${pct(r.avg)}%</td>
        <td class="mono">${pct(r.wf)}%</td>
        <td class="mono">${r.t50 > 0 ? r.t50 + " 天" : "未达成"}</td>
      </tr>`).join("")}</tbody>
    </table>
    <p class="tiny muted" style="padding:10px 20px 14px">仿真设置：同等 ${sim.days} 天、每日容量 ${(sim.dailyMin / 60).toFixed(1)}h、执行偏差 13%；初始掌握度取线上融合估计（难度加权基线 + BKT 时序校正），虚拟学习者按 sigmoid(3.6·(真实掌握−难度−0.85·缺失先修比例)) 作答。同一随机种子，仅排序策略不同：统一计划按教材顺序平均推进，贪心顺序只看考频，本文方法按画像得分 + 先修就绪 + 两步前瞻择优。知识点覆盖率 = 计划实际触达的知识点占比；掌握度提升 = 期末与当前平均掌握度之差。</p>`
    : `<div class="empty">尚未运行对照实验<br><button class="btn primary sm" style="margin-top:12px" onclick="App.runSim()">运行三种策略对照仿真</button></div>`;

  return `
  <div class="grid g-2-1">
    <div class="card">
      <div class="card-h"><h3>掌握度趋势</h3><span class="hint">每次打卡记录一次快照</span></div>
      <div style="padding:10px 14px 6px">${history.length < 2 ? `<div class="empty">打卡 2 天以上即可看到掌握度趋势</div>` : lineChart(history, d.today)}</div>
    </div>
    <div class="card">
      <div class="card-h"><h3>当前画像快照</h3></div>
      <div style="padding:8px 18px 14px">
        ${d.subjects.map(s => `<div style="padding:7px 0">
          <div class="between"><span class="tiny">${esc(s.name)}</span><span class="tiny mono muted">${pct(s.mastery)}%</span></div>
          <div style="margin-top:5px">${bar(s.mastery, s.color)}</div>
        </div>`).join("")}
        <hr class="sep">
        <div class="kv"><span>平均完成率</span><b>${d.avgCompletion ? pct(d.avgCompletion) + "%" : "—"}</b></div>
        <div class="kv"><span>重规划次数</span><b>${d.replanCount}</b></div>
      </div>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-h"><h3>策略对照实验</h3><span class="hint">统一计划 / 贪心顺序 / 本文方法</span>
      <div class="right"><button class="btn sm primary" onclick="App.runSim()">${sim ? "重新运行" : "运行仿真"}</button></div></div>
    <div class="scroll-x">${simHtml}</div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-h"><h3>小组试用检验</h3><span class="hint">满意度 / 可用性 / 负荷感 / 学习增益</span>
      <div class="right"><button class="btn sm primary" onclick="App.openTrial()">记录试用反馈</button></div></div>
    ${trialHtml}
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-h"><h3>重规划日志</h3><span class="hint">触发条件与调整幅度</span></div>
    ${d.replans.length ? `<div class="scroll-x"><table><thead><tr><th>日期</th><th>触发原因</th><th>保留天数</th><th>调整条目</th><th>计划总量</th></tr></thead>
      <tbody>${d.replans.map(r => `<tr><td class="mono">${r.at}</td><td>${esc(r.reason)}</td><td class="mono">${r.keep}</td>
        <td class="mono">${r.changed}</td><td class="mono">${r.total}</td></tr>`).join("")}</tbody></table></div>`
      : `<div class="empty">暂无重规划记录</div>`}
  </div>

  <div class="card" style="margin-top:16px">
    <div class="card-h"><h3>数据管理</h3><span class="hint">数据存于服务端 SQLite，可导出 JSON 备份</span></div>
    <div style="padding:14px 20px;display:flex;gap:10px;flex-wrap:wrap">
      <button class="btn" onclick="App.seedDemo()">载入演示数据</button>
      <button class="btn" onclick="App.exportJSON()">导出画像与记录 JSON</button>
      <button class="btn" onclick="App.resetData()">清空全部数据</button>
    </div>
  </div>`;
}
