/* 应用入口：会话、路由、全局动作 */
import { api, tokenStore } from "./api.js";
import { store } from "./store.js";
import { closeModal, openModal, toast } from "./ui.js";
import {
  diffDays, esc, jsStr, masteryColor, mmdd, pct, todayStr, weekName,
} from "./utils.js";
import { dashboardView } from "./views/dashboard.js";
import { graphView } from "./views/graph.js";
import { mistakesView } from "./views/mistakes.js";
import { planView } from "./views/plan.js";
import { profileView } from "./views/profile.js";
import { reviewView } from "./views/review.js";
import { tasksView } from "./views/tasks.js";

const NAV = [
  { k: "dash", t: "概览", ico: "◎" },
  { k: "profile", t: "学习画像", ico: "▤" },
  { k: "graph", t: "知识图谱", ico: "◈" },
  { k: "plan", t: "路径规划", ico: "⇢" },
  { k: "tasks", t: "今日任务", ico: "✓" },
  { k: "mistakes", t: "错题本", ico: "✎" },
  { k: "review", t: "复盘与实验", ico: "◔" },
];
const SHORT = {
  dash: "概览", profile: "画像", graph: "图谱", plan: "规划",
  tasks: "任务", mistakes: "错题", review: "复盘",
};
const META = {
  dash: ["概览", "画像 · 图谱 · 路径 · 执行 四层联动"],
  profile: ["学习画像", "三维画像建模：基础属性 / 能力属性 / 行为属性"],
  graph: ["知识图谱", "科目 → 章节 → 知识点 → 题型 四级结构，含先修、难度、考频"],
  plan: ["路径规划", "掌握度驱动 + 先修约束 + 时预算 + 负荷上限的按日排程"],
  tasks: ["今日任务", "执行打卡与掌握度增量更新，触发条件满足时自动重规划"],
  mistakes: ["错题本", "低分作答自动收录，复盘闭环反哺掌握度与排程"],
  review: ["复盘与实验", "掌握度趋势、策略对照、小组试用验收与重规划日志"],
};

const $ = id => document.getElementById(id);
const viewEl = () => $("view");

function routeKey() {
  const key = (location.hash || "#dash").slice(1);
  return META[key] ? key : "dash";
}

function showLogin(message = "") {
  $("boot").classList.add("hide");
  $("app").classList.add("hide");
  $("login").classList.remove("hide");
  $("layer").innerHTML = "";
  updateAuthTab("login");
  if (message) setLoginError(message);
  else clearLoginError();
  setTimeout(() => $("username")?.focus(), 80);
}

function showApp() {
  $("boot").classList.add("hide");
  $("login").classList.add("hide");
  $("app").classList.remove("hide");
}

function setLoginError(message) {
  const node = $("loginError");
  node.textContent = message;
  node.classList.add("on");
}
function clearLoginError() {
  const node = $("loginError");
  node.textContent = "";
  node.classList.remove("on");
}

function updateAuthTab(tab) {
  App.authTab = tab;
  document.querySelectorAll(".auth-tabs button").forEach(btn => {
    btn.classList.toggle("on", btn.dataset.tab === tab);
  });
  $("displayNameField").classList.toggle("hide", tab !== "register");
  $("authSubmit").textContent = tab === "login" ? "登录" : "注册并进入";
}

const App = {
  busy: false,
  saveTimer: null,
  authTab: "login",
  pendingHash: null,

  /* ---------- 启动与认证 ---------- */
  async boot() {
    if (!tokenStore.get()) {
      showLogin();
      return;
    }
    try {
      const data = await api.me();
      store.user = data.user;
      showApp();
      if (!location.hash || !META[location.hash.slice(1)]) {
        this.pendingHash = "#dash";
        location.hash = "#dash";
      }
      await this.render();
    } catch (err) {
      showLogin(err.status === 401 ? "登录已过期，请重新登录" : err.message);
    }
  },

  setAuthTab(tab) {
    updateAuthTab(tab);
    clearLoginError();
  },

  fillDemo() {
    this.setAuthTab("login");
    $("username").value = "demo";
    $("password").value = "demo1234";
    $("password").focus();
  },

  async submitAuth(event) {
    event.preventDefault();
    const username = $("username").value.trim();
    const password = $("password").value;
    if (!username || password.length < 6) {
      setLoginError("请输入用户名与至少 6 位密码");
      return;
    }
    const button = $("authSubmit");
    const original = button.textContent;
    button.disabled = true;
    button.textContent = this.authTab === "login" ? "登录中…" : "创建中…";
    try {
      const payload = { username, password };
      if (this.authTab === "register") {
        payload.display_name = $("displayName").value.trim();
      }
      const data = this.authTab === "login"
        ? await api.login(payload)
        : await api.register(payload);
      tokenStore.set(data.token);
      store.reset();
      store.user = data.user;
      showApp();
      if (!location.hash || !META[location.hash.slice(1)]) {
        this.pendingHash = "#dash";
        location.hash = "#dash";
      }
      await this.render();
      toast(`欢迎，${data.user.displayName}`);
    } catch (err) {
      setLoginError(err.message);
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  },

  async logout() {
    try { await api.logout(); } catch { /* 会话可能已失效，直接退出 */ }
    tokenStore.clear();
    store.reset();
    history.replaceState(null, "", location.pathname);
    showLogin("已退出登录");
  },

  /* ---------- 搜索与主题 ---------- */
  initTheme() {
    let saved = "";
    try { saved = localStorage.getItem("kaoyan.theme") || ""; } catch { /* 无痕模式 */ }
    document.body.dataset.theme = saved === "dark" ? "dark" : "light";
  },

  toggleTheme() {
    const dark = document.body.dataset.theme !== "dark";
    document.body.dataset.theme = dark ? "dark" : "light";
    try { localStorage.setItem("kaoyan.theme", dark ? "dark" : "light"); } catch { /* 忽略 */ }
    this.syncChrome(routeKey());
    toast(dark ? "已切换到深色模式" : "已切换到浅色模式");
  },

  openSearch() {
    if (!store.user) return;
    this.searchResults = [];
    openModal("搜索知识点", `
      <div class="search-wrap">
        <input id="searchInput" class="input" autocomplete="off"
          placeholder="知识点 / 章节 / 科目，回车打开第一个结果"
          oninput="App.searchInput(this.value)" onkeydown="App.searchKey(event)">
        <div id="searchResults" class="search-results">
          <div class="tiny muted" style="padding:14px 4px">输入关键词开始搜索，支持章节与科目名</div>
        </div>
        <div class="tiny muted" style="padding:10px 4px 0">Ctrl+K 随时唤起 · Esc 关闭</div>
      </div>`,
      `<button class="btn" onclick="closeModal()">关闭</button>`);
    setTimeout(() => $("searchInput")?.focus(), 60);
  },

  searchInput(value) {
    clearTimeout(this.searchTimer);
    const q = value.trim();
    const box = $("searchResults");
    if (!box) return;
    if (!q) {
      this.searchResults = [];
      box.innerHTML = `<div class="tiny muted" style="padding:14px 4px">输入关键词开始搜索，支持章节与科目名</div>`;
      return;
    }
    box.innerHTML = `<div class="tiny muted" style="padding:14px 4px">搜索中…</div>`;
    this.searchTimer = setTimeout(() => this.runSearch(q), 180);
  },

  async runSearch(q) {
    try {
      const data = await api.search(q);
      if ($("searchInput")?.value.trim() !== q) return;
      this.searchResults = data.items || [];
      const box = $("searchResults");
      if (!box) return;
      if (!this.searchResults.length) {
        box.innerHTML = `<div class="empty" style="padding:20px 0">没有匹配的知识点，试试更短的关键词</div>`;
        return;
      }
      box.innerHTML = this.searchResults.map((it, i) => `
        <button class="search-row" onclick="App.openSearchResult(${i})">
          <span class="mk-dot" style="background:${esc(it.color)}"></span>
          <span class="sr-name">${esc(it.name)}</span>
          <span class="sr-meta">${esc(it.subjectName)} · ${esc(it.chapter)}</span>
          <span class="sr-val mono" style="color:${masteryColor(it.mastery)}">${pct(it.mastery)}%</span>
        </button>`).join("");
    } catch (err) {
      const box = $("searchResults");
      if (box) box.innerHTML = `<div class="tiny" style="color:var(--bad);padding:10px 4px">${esc(err.message)}</div>`;
    }
  },

  openSearchResult(index) {
    const item = (this.searchResults || [])[index];
    if (!item) return;
    closeModal();
    this.node(item.id);
  },

  searchKey(event) {
    if (event.key === "Enter" && this.searchResults?.length) {
      event.preventDefault();
      this.openSearchResult(0);
    } else if (event.key === "Escape") {
      closeModal();
    }
  },

  /* ---------- 路由与渲染 ---------- */
  go(key) {
    if (location.hash === "#" + key) this.render();
    else location.hash = key;
  },

  async render() {
    if (!store.user) return;
    const route = routeKey();
    if (this.saveTimer) {
      clearTimeout(this.saveTimer);
      this.saveTimer = null;
      await this.saveProfile();
    }
    this.syncChrome(route);
    viewEl().innerHTML = `<div class="empty"><div class="spinner" style="margin:0 auto 12px"></div>正在加载…</div>`;
    try {
      if (route === "dash") {
        store.dashboard = await api.dashboard();
        store.hasPlan = !!store.dashboard.planSummary;
        viewEl().innerHTML = dashboardView(store.dashboard);
      } else if (route === "profile") {
        store.profile = await api.profile();
        viewEl().innerHTML = profileView(store.profile);
      } else if (route === "graph") {
        store.graph = await api.graph();
        if (!store.graph.subjects.some(s => s.id === store.graphSub)) {
          store.graphSub = store.graph.subjects[0]?.id || "math";
        }
        viewEl().innerHTML = graphView(store.graph, store.graphSub);
      } else if (route === "plan") {
        const [planRes, profileRes] = await Promise.all([
          api.currentPlan(), api.profile(),
        ]);
        store.plan = planRes.plan;
        store.hasPlan = !!planRes.plan;
        store.profile = profileRes;
        viewEl().innerHTML = planView(profileRes.profile, planRes.plan, store.planDays);
      } else if (route === "tasks") {
        store.tasks = await api.tasksToday();
        viewEl().innerHTML = tasksView(store.tasks);
      } else if (route === "mistakes") {
        store.mistakes = await api.mistakes();
        viewEl().innerHTML = mistakesView(store.mistakes, store.mistakeFilter);
      } else if (route === "review") {
        store.review = await api.review();
        viewEl().innerHTML = reviewView(store.review, store.sim);
      }
      this.syncChrome(route);
    } catch (err) {
      if (err.status === 401) return;
      viewEl().innerHTML = `<div class="card"><div class="empty">
        加载失败：${esc(err.message)}<br>
        <button class="btn sm" style="margin-top:12px" onclick="App.render()">重试</button>
      </div></div>`;
    }
  },

  syncChrome(route) {
    if (!store.user) return;
    const [title, sub] = META[route] || META.dash;
    $("pageTitle").textContent = title;
    $("pageSub").textContent = sub;

    const remaining = store.tasks
      ? store.tasks.total - store.tasks.doneCount
      : store.dashboard
        ? store.dashboard.kpi.total - store.dashboard.kpi.done
        : 0;
    const openMistakes = store.mistakes?.summary?.open || 0;
    $("nav").innerHTML = NAV.map(n => {
      const dot = (n.k === "tasks" && remaining > 0)
        || (n.k === "mistakes" && openMistakes > 0);
      return `
      <button class="nav-item ${n.k === route ? "on" : ""}" onclick="App.go('${n.k}')">
        <span class="nav-ico">${n.ico}</span><span>${n.t}</span>
        ${dot ? `<span class="dot"></span>` : ""}
      </button>`;
    }).join("");

    const mobile = $("mobileNav");
    if (mobile) {
      mobile.innerHTML = NAV.map(n => `
        <button class="mn-item ${n.k === route ? "on" : ""}" onclick="App.go('${n.k}')">
          <span class="mn-ico">${n.ico}</span><span>${SHORT[n.k] || n.t}</span>
          ${n.k === "tasks" && remaining > 0 ? `<i class="mn-dot"></i>` : ""}
        </button>`).join("");
    }

    const profile = store.profile?.profile || store.user.profile || {};
    const name = profile.name || store.user.displayName || "未命名";
    $("sideName").textContent = name;
    $("sideAvatar").textContent = name.slice(0, 1);
    $("sideTarget").textContent = `${profile.school || "目标院校"} · ${profile.major || "待设置"}`;

    const today = todayStr();
    const examDate = profile.examDate;
    const left = examDate ? Math.max(0, diffDays(today, examDate)) : "—";
    const dark = document.body.dataset.theme === "dark";
    $("topRight").innerHTML = `
      <button class="icon-btn" title="搜索知识点（Ctrl+K）" onclick="App.openSearch()">⌕</button>
      <button class="icon-btn" title="切换${dark ? "浅色" : "深色"}模式" onclick="App.toggleTheme()">${dark ? "☀" : "☾"}</button>
      <span class="pill">${today} ${weekName(today)}</span>
      <span class="pill ${typeof left === "number" && left < 90 ? "warn" : ""}">距初试 <b>${left}</b> ${typeof left === "number" ? "天" : ""}</span>
      <button class="btn sm" onclick="App.doReplan()">重规划</button>
      <button class="btn sm primary" onclick="App.genPlan()">${store.hasPlan ? "更新路径" : "生成路径"}</button>`;
  },

  graph(sid) {
    store.graphSub = sid;
    this.render();
  },

  /* ---------- 画像参数 ---------- */
  setP(path, raw, numeric, labelId) {
    if (!store.profile?.profile) return;
    const p = store.profile.profile;
    const parts = path.split(".");
    const value = numeric ? Number(raw) : raw;
    if (parts.length === 2) {
      p[parts[0]] = { ...(p[parts[0]] || {}), [parts[1]]: value };
    } else {
      p[parts[0]] = value;
    }

    const label = document.getElementById(labelId || "lab-" + path);
    if (label) label.textContent = this.profileLabel(path, value, p);
    if (parts[0] === "weights") this.refreshWeightLabels();
    if (["name", "school", "major", "examDate"].includes(path)) {
      store.user.profile = { ...p };
      this.syncChrome(routeKey());
    }

    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => {
      this.saveTimer = null;
      this.saveProfile();
    }, 350);
  },

  profileLabel(path, value, profile) {
    if (path === "dailyMin") return (Number(value) / 60).toFixed(1) + " 小时";
    if (path === "targetMastery") return pct(Number(value)) + "%";
    if (path === "subjectCap") return value + "%";
    if (path === "horizon") return value + " 天";
    if (path.startsWith("weights.")) {
      const key = path.split(".")[1];
      const weights = profile.weights || {};
      const sum = ["gap", "freq", "fit", "pre"]
        .reduce((acc, k) => acc + Number(weights[k] || 0), 0) || 1;
      return Math.round(Number(value) / sum * 100) + "%";
    }
    return value;
  },

  refreshWeightLabels() {
    const weights = store.profile?.profile?.weights;
    if (!weights) return;
    const sum = ["gap", "freq", "fit", "pre"]
      .reduce((acc, k) => acc + Number(weights[k] || 0), 0) || 1;
    ["gap", "freq", "fit", "pre"].forEach(key => {
      const el = document.getElementById("lab-weights." + key);
      if (el) el.textContent = Math.round(Number(weights[key] || 0) / sum * 100) + "%";
    });
  },

  async saveProfile() {
    if (!store.profile?.profile) return;
    const p = store.profile.profile;
    try {
      const response = await api.updateProfile({
        name: p.name,
        school: p.school,
        major: p.major,
        combo: p.combo,
        examDate: p.examDate,
        dailyMin: p.dailyMin,
        restDay: p.restDay,
        targetMastery: p.targetMastery,
        horizon: p.horizon,
        subjectCap: p.subjectCap,
        weights: p.weights,
        baseline: p.baseline,
      });
      store.profile = response;
      store.user.profile = response.profile;
      store.dashboard = null;
      store.plan = null;
      store.tasks = null;
      store.graph = null;
      this.syncChrome(routeKey());
    } catch (err) {
      toast(err.message);
    }
  },

  /* ---------- 路径 ---------- */
  async exportPlan(format) {
    try {
      const blob = await api.exportPlan(format);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `考研学习路径.${format === "md" ? "md" : "ics"}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
      toast(`已导出${format === "md" ? " Markdown 清单" : "日历 ICS 文件"}`);
    } catch (err) {
      toast(err.message);
    }
  },

  async genPlan() {
    if (this.busy) return;
    this.busy = true;
    try {
      const response = await api.generatePlan();
      store.plan = response.plan;
      store.hasPlan = true;
      store.dashboard = null;
      store.tasks = null;
      toast(response.message);
      await this.render();
    } catch (err) {
      toast(err.message);
    } finally {
      this.busy = false;
    }
  },

  async doReplan() {
    if (this.busy) return;
    this.busy = true;
    try {
      const response = await api.replan();
      store.plan = response.plan;
      store.hasPlan = true;
      store.dashboard = null;
      store.tasks = null;
      toast(response.message);
      await this.render();
    } catch (err) {
      toast(err.message);
    } finally {
      this.busy = false;
    }
  },

  moreDays() {
    store.planDays += 7;
    this.render();
  },

  /* ---------- 知识点 ---------- */
  async node(id) {
    try {
      const d = await api.knowledgePoint(id);
      const kp = d.kp, sc = d.priority;
      const preNames = d.pre.map(x =>
        `<span class="chip grey">${esc(x.name)} · ${pct(x.mastery)}%</span>`).join("");
      const nextNames = d.next.map(x =>
        `<span class="chip grey">${esc(x.name)}</span>`).join("");
      const body = `
        <div class="tiny muted" style="margin-bottom:14px">${esc(kp.subjectName)} › ${esc(kp.chapter)} › 知识点 › 题型</div>
        <div class="between">
          <div><div class="tiny muted">掌握度估计</div><div style="font-size:28px;font-weight:800;color:${masteryColor(d.mastery)};line-height:1.2">${pct(d.mastery)}%</div></div>
          <div style="text-align:right"><div class="tiny muted">已练习</div><div class="mono" style="font-size:18px;font-weight:700">${d.records.count} 次</div></div>
        </div>
        <div style="margin:12px 0 16px">${`<div class="bar"><i style="width:${d.mastery * 100}%;background:${masteryColor(d.mastery)}"></i></div>`}</div>
        <div class="kv"><span>难度加权基线</span><b>${pct(d.baseline)}%</b></div>
        <div class="kv"><span>KT 时序估计</span><b>${d.kt === null || d.kt === undefined ? "样本不足" : pct(d.kt) + "%"}</b></div>
        <div class="kv"><span>估计置信度</span><b>${pct(d.estimate.confidence)}% · ${esc(d.estimate.source)}</b></div>
        <div class="kv"><span>难度系数</span><b>${kp.difficulty.toFixed(2)}</b></div>
        <div class="kv"><span>考频权重</span><b>${kp.frequency.toFixed(2)}</b></div>
        <div class="kv"><span>建议安排</span><b>${d.suggest.minutes} 分钟 · ${d.suggest.type === "new" ? "新学" : d.suggest.type === "prac" ? "强化" : "复盘"}</b></div>
        <div class="kv"><span>题型层级</span><b>${kp.types.join(" / ")}</b></div>
        <div class="kv"><span>优先级得分</span><b class="mono">${sc.s.toFixed(3)}</b></div>
        <div class="tiny muted" style="margin-top:6px">分解：缺口 ${sc.parts.gap.toFixed(2)} ＋ 考频 ${sc.parts.freq.toFixed(2)} ＋ 匹配 ${sc.parts.fit.toFixed(2)} ＋ 先修 ${sc.parts.pre.toFixed(2)} ＋ 探索 ${sc.parts.explore.toFixed(2)}</div>
        <div style="margin-top:16px"><div class="tiny muted" style="margin-bottom:6px">先修依赖</div><div style="display:flex;gap:6px;flex-wrap:wrap">${preNames || '<span class="tiny muted">无（起点知识点）</span>'}</div></div>
        <div style="margin-top:12px"><div class="tiny muted" style="margin-bottom:6px">直接后继</div><div style="display:flex;gap:6px;flex-wrap:wrap">${nextNames || '<span class="tiny muted">无</span>'}</div></div>`;
      openModal(esc(kp.name), body,
        `<button class="btn" onclick="closeModal()">关闭</button>
         <button class="btn" onclick="App.openMistakeModal('${id}','${jsStr(kp.name)}')">加入错题本</button>
         <button class="btn" onclick="App.prac('${id}',0,${d.suggest.minutes})">做错了</button>
         <button class="btn primary" onclick="App.prac('${id}',1,${d.suggest.minutes})">做对了</button>`);
    } catch (err) {
      toast(err.message);
    }
  },

  async prac(id, ok, minutes) {
    try {
      const response = await api.practice(id, {
        quality: ok ? 1 : 0.15,
        minutes,
      });
      closeModal();
      store.dashboard = null;
      store.tasks = null;
      store.graph = null;
      store.profile = null;
      store.mistakes = null;
      toast(`已记录练习，掌握度更新为 ${pct(response.mastery)}%${response.autoMistake ? "，已收录到错题本" : ""}`);
      await this.render();
    } catch (err) {
      toast(err.message);
    }
  },

  async explain(date, id) {
    try {
      const d = await api.knowledgePoint(id);
      const kp = d.kp, sc = d.priority;
      const body = `
        <div class="tiny muted" style="margin-bottom:12px">${mmdd(date)} · ${esc(kp.subjectName)} · ${esc(kp.chapter)}</div>
        <div class="kv"><span>当前掌握度</span><b>${pct(sc.m)}%</b></div>
        <div class="kv"><span>估计依据</span><b>${esc(d.estimate.source)} · ${d.estimate.samples} 次 · 置信 ${pct(d.estimate.confidence)}%</b></div>
        <div class="kv"><span>难度 / 考频</span><b>${kp.difficulty.toFixed(2)} / ${kp.frequency.toFixed(2)}</b></div>
        <div class="kv"><span>排入时长</span><b>${d.suggest.minutes} 分钟（${d.suggest.type === "new" ? "新学" : d.suggest.type === "prac" ? "强化" : "复盘"}）</b></div>
        <div class="kv"><span>先修就绪</span><b>${sc.pre ? "已满足" : "未满足（需先补前置）"}</b></div>
        <hr class="sep">
        <div class="tiny" style="font-weight:600;margin-bottom:8px">为什么排在这里</div>
        <div class="kv"><span>掌握缺口贡献</span><b>${sc.parts.gap.toFixed(3)}</b></div>
        <div class="kv"><span>考频权重贡献</span><b>${sc.parts.freq.toFixed(3)}</b></div>
        <div class="kv"><span>难度匹配贡献</span><b>${sc.parts.fit.toFixed(3)}</b></div>
        <div class="kv"><span>先修就绪贡献</span><b>${sc.parts.pre.toFixed(3)}</b></div>
        <div class="kv"><span>诊断探索贡献</span><b>${(sc.parts.explore || 0).toFixed(3)}</b></div>
        <div class="kv"><span>综合得分</span><b class="mono" style="color:var(--brand)">${sc.s.toFixed(3)}</b></div>
        <p class="tiny muted" style="margin-top:12px;line-height:1.8">先修顺序由拓扑排序保证：只有当全部前置知识点达标（≥55%）或已在本计划更早位置出现时，该知识点才进入候选集；随后在每日时间预算、单科占比与负荷上限约束下，用宽度 4、两步前瞻的 beam search 启发式择优排入，掌握度由难度加权基线与 BKT 知识追踪融合估计。</p>`;
      openModal("排程依据", body, `<button class="btn" onclick="closeModal()">关闭</button>`);
    } catch (err) {
      toast(err.message);
    }
  },

  /* ---------- 今日任务 ---------- */
  async check(id, quality, minutes) {
    try {
      const response = await api.checkTask(id, { quality, minutes });
      store.tasks = response;
      store.dashboard = null;
      store.graph = null;
      store.profile = null;
      store.mistakes = null;
      toast(`已打卡，掌握度更新为 ${pct(response.mastery)}%${response.autoMistake ? "，已收录到错题本" : ""}`);
      await this.render();
    } catch (err) {
      toast(err.message);
    }
  },

  async uncheck(id) {
    try {
      const response = await api.uncheckTask(id);
      store.tasks = response;
      store.dashboard = null;
      store.graph = null;
      store.profile = null;
      store.mistakes = null;
      toast("已撤销该条打卡记录，自动收录的错题同步回滚");
      await this.render();
    } catch (err) {
      toast(err.message);
    }
  },

  async submitDay() {
    try {
      const response = await api.submitDay();
      store.dashboard = null;
      store.tasks = null;
      store.profile = null;
      toast(response.message);
      await this.render();
      if ((response.alerts || []).some(a => ["执行偏离", "任务未完成"].includes(a.key))) {
        setTimeout(() => {
          if (confirm("检测到任务完成率偏低，是否按当前进度重规划？")) this.doReplan();
        }, 450);
      }
    } catch (err) {
      toast(err.message);
    }
  },

  /* ---------- 错题本 ---------- */
  setMistakeFilter(status, subject) {
    store.mistakeFilter = { status, subject };
    this.refreshMistakes();
  },

  refreshMistakes() {
    if (routeKey() === "mistakes" && store.mistakes) {
      viewEl().innerHTML = mistakesView(store.mistakes, store.mistakeFilter);
      this.syncChrome(routeKey());
    }
  },

  reviewMistake(kpId) {
    this.node(kpId);
  },

  async setMistakeStatus(id, status) {
    try {
      const data = await api.updateMistake(id, { status });
      store.mistakes = data;
      toast(data.message);
      this.refreshMistakes();
    } catch (err) {
      toast(err.message);
    }
  },

  editMistake(id) {
    const item = (store.mistakes?.items || []).find(x => x.id === id);
    if (!item) return;
    const reasons = store.mistakes?.summary?.reasons
      || ["概念不清", "计算失误", "审题偏差", "记忆遗漏", "方法不熟"];
    openModal("错题笔记", `
      <div class="tiny muted" style="margin-bottom:12px">${esc(item.subjectName)} · ${esc(item.chapter)} · ${esc(item.name)}</div>
      <div class="field"><label>错因</label><select id="mkReason" class="input">
        ${reasons.map(r => `<option ${r === item.reason ? "selected" : ""}>${esc(r)}</option>`).join("")}
      </select></div>
      <div class="field" style="margin-top:12px"><label>笔记（错在哪一步 / 正确思路）</label>
        <textarea id="mkNote" class="input" style="height:96px;padding:9px 11px;resize:vertical"
          placeholder="例如：第 2 步极限替换忽略了适用条件，应先验证等价无穷小">${esc(item.note)}</textarea></div>`,
      `<button class="btn" onclick="closeModal()">取消</button>
       <button class="btn primary" onclick="App.saveMistake(${id})">保存</button>`);
  },

  async saveMistake(id) {
    try {
      const data = await api.updateMistake(id, {
        reason: $("mkReason").value,
        note: $("mkNote").value.trim(),
      });
      closeModal();
      store.mistakes = data;
      toast(data.message);
      this.refreshMistakes();
    } catch (err) {
      toast(err.message);
    }
  },

  async deleteMistake(id) {
    if (!confirm("确认删除该错题记录？")) return;
    try {
      const data = await api.deleteMistake(id);
      store.mistakes = data;
      toast(data.message);
      this.refreshMistakes();
    } catch (err) {
      toast(err.message);
    }
  },

  openMistakeModal(kpId, name) {
    const reasons = ["概念不清", "计算失误", "审题偏差", "记忆遗漏", "方法不熟"];
    openModal("加入错题本", `
      <div class="tiny muted" style="margin-bottom:12px">${esc(name || kpId)}</div>
      <div class="field"><label>错因</label><select id="mkReason" class="input">
        ${reasons.map(r => `<option>${r}</option>`).join("")}
      </select></div>
      <div class="field" style="margin-top:12px"><label>笔记（可选）</label>
        <textarea id="mkNote" class="input" style="height:90px;padding:9px 11px;resize:vertical"
          placeholder="错在哪一步 / 正确思路是什么"></textarea></div>`,
      `<button class="btn" onclick="closeModal()">取消</button>
       <button class="btn primary" onclick="App.confirmAddMistake('${kpId}')">加入错题本</button>`);
  },

  async confirmAddMistake(kpId) {
    try {
      const data = await api.createMistake({
        kpId,
        reason: $("mkReason").value,
        note: $("mkNote").value.trim(),
      });
      store.mistakes = data;
      closeModal();
      toast(data.message);
      this.refreshMistakes();
    } catch (err) {
      toast(err.message);
    }
  },

  /* ---------- 实验与数据 ---------- */
  async runSim() {
    try {
      const response = await api.simulate();
      store.sim = response.sim;
      await this.render();
      toast("仿真完成，见下方对照表");
    } catch (err) {
      toast(err.message);
    }
  },

  /* ---------- 小组试用 ---------- */
  openTrial() {
    const scoreOptions = value => [1, 2, 3, 4, 5].map(i =>
      `<option value="${i}" ${i === value ? "selected" : ""}>${i}</option>`).join("");
    const body = `
      <div class="grid g2">
        <div class="field"><label>参与者</label><input id="trialParticipant" class="input" placeholder="如：张同学"></div>
        <div class="field"><label>小组</label><select id="trialGroup" class="input">
          <option value="A组">A组（本系统）</option><option value="B组">B组（对照）</option><option value="C组">C组</option>
        </select></div>
        <div class="field"><label>试用版本</label><input id="trialVersion" class="input" value="v2.0"></div>
        <div class="field"><label>完成率（%）</label><input id="trialCompletion" class="input" type="number" min="0" max="100" step="1" value="80"></div>
        <div class="field"><label>满意度（1–5）</label><select id="trialSatisfaction" class="input">${scoreOptions(4)}</select></div>
        <div class="field"><label>可用性（1–5）</label><select id="trialUsability" class="input">${scoreOptions(4)}</select></div>
        <div class="field"><label>负荷感（1 低–5 高）</label><select id="trialWorkload" class="input">${scoreOptions(3)}</select></div>
        <div class="field"><label>掌握度提升（%）</label><input id="trialGain" class="input" type="number" min="0" max="100" step="1" value="8"></div>
      </div>
      <div class="field" style="margin-top:12px"><label>意见与问题</label>
        <textarea id="trialComment" class="input" style="height:76px;padding:9px 11px;resize:vertical" placeholder="例如：任务粒度合适，但周末负荷偏高"></textarea>
      </div>
      <p class="tiny muted" style="margin-top:10px;line-height:1.7">建议同一小组使用同一版本；若做 A/B 对照，请保持测评口径与试用周期一致。</p>`;
    openModal("记录小组试用反馈", body,
      `<button class="btn" onclick="closeModal()">取消</button>
       <button class="btn primary" onclick="App.saveTrial()">保存反馈</button>`);
  },

  async saveTrial() {
    const participant = $("trialParticipant").value.trim();
    const completion = Number($("trialCompletion").value);
    const masteryGain = Number($("trialGain").value);
    if (!participant) {
      toast("请填写参与者");
      return;
    }
    if (!Number.isFinite(completion) || !Number.isFinite(masteryGain)) {
      toast("完成率与掌握度提升需为数字");
      return;
    }
    try {
      const response = await api.createTrial({
        participant,
        groupName: $("trialGroup").value,
        version: $("trialVersion").value.trim() || "v2.0",
        satisfaction: Number($("trialSatisfaction").value),
        usability: Number($("trialUsability").value),
        workload: Number($("trialWorkload").value),
        completion: Math.min(1, Math.max(0, completion / 100)),
        masteryGain: Math.min(1, Math.max(0, masteryGain / 100)),
        comment: $("trialComment").value.trim(),
      });
      closeModal();
      store.review = null;
      toast(response.message);
      await this.render();
    } catch (err) {
      toast(err.message);
    }
  },

  async removeTrial(id) {
    if (!confirm("确认删除这条试用反馈？")) return;
    try {
      const response = await api.deleteTrial(id);
      store.review = null;
      toast(response.message);
      await this.render();
    } catch (err) {
      toast(err.message);
    }
  },

  async seedDemo() {
    try {
      const response = await api.seedDemo();
      store.clearData();
      store.sim = null;
      store.hasPlan = true;
      toast(response.message);
      await this.render();
    } catch (err) {
      toast(err.message);
    }
  },

  async exportJSON() {
    try {
      const data = await api.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "学习画像与路径数据.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
      toast("已导出 JSON");
    } catch (err) {
      toast(err.message);
    }
  },

  async resetData() {
    if (!confirm("确认清空当前账号的画像、练习记录与计划？")) return;
    try {
      const response = await api.resetData();
      store.reset();
      store.user = (await api.me()).user;
      toast(response.message);
      await this.render();
    } catch (err) {
      toast(err.message);
    }
  },
};

window.App = App;
window.addEventListener("hashchange", () => {
  if (App.pendingHash && location.hash === App.pendingHash) {
    App.pendingHash = null;
    return;
  }
  App.render();
});
window.addEventListener("auth:expired", () => {
  store.reset();
  showLogin("登录已过期，请重新登录");
});

document.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    if (store.user) App.openSearch();
  }
});

App.setAuthTab("login");
App.initTheme();
App.boot();
