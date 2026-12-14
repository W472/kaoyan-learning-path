/* REST API 客户端：统一附带 Bearer Token 与错误处理 */
const TOKEN_KEY = "kaoyan.token";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY) || "",
  set: value => localStorage.setItem(TOKEN_KEY, value),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

async function request(path, { method = "GET", body } = {}) {
  const headers = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (err) {
    throw new ApiError("网络连接失败，请确认后端服务已启动", 0);
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try { data = JSON.parse(text); } catch { data = { detail: text }; }
  }

  if (!response.ok) {
    if (response.status === 401 && token) {
      tokenStore.clear();
      window.dispatchEvent(new CustomEvent("auth:expired"));
    }
    const detail = data && data.detail;
    const message = typeof detail === "string"
      ? detail
      : Array.isArray(detail) && detail.length
        ? detail[0].msg || "请求参数不正确"
        : `请求失败（${response.status}）`;
    throw new ApiError(message, response.status);
  }
  return data;
}

export const api = {
  // 认证
  login: body => request("/api/auth/login", { method: "POST", body }),
  register: body => request("/api/auth/register", { method: "POST", body }),
  me: () => request("/api/auth/me"),
  logout: () => request("/api/auth/logout", { method: "POST" }),

  // 画像 / 看板
  dashboard: () => request("/api/dashboard"),
  profile: () => request("/api/profile"),
  updateProfile: patch => request("/api/profile", { method: "PUT", body: patch }),

  // 图谱与知识点
  graph: () => request("/api/graph"),
  knowledgePoint: id => request(`/api/knowledge-points/${encodeURIComponent(id)}`),
  search: q => request(`/api/search?q=${encodeURIComponent(q)}`),
  practice: (id, body) => request(
    `/api/knowledge-points/${encodeURIComponent(id)}/practice`,
    { method: "POST", body },
  ),

  // 计划
  currentPlan: () => request("/api/plans/current"),
  generatePlan: () => request("/api/plans/generate", { method: "POST" }),
  replan: () => request("/api/plans/replan", { method: "POST" }),
  exportPlan: async format => {
    const token = tokenStore.get();
    let response;
    try {
      response = await fetch(`/api/plans/export?format=${format}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
    } catch {
      throw new ApiError("网络连接失败，请确认后端服务已启动", 0);
    }
    if (!response.ok) {
      let detail = `导出失败（${response.status}）`;
      try {
        const data = await response.json();
        if (data && data.detail) detail = data.detail;
      } catch { /* 非 JSON 错误体 */ }
      throw new ApiError(detail, response.status);
    }
    return response.blob();
  },

  // 今日任务
  tasksToday: () => request("/api/tasks/today"),
  checkTask: (id, body) => request(
    `/api/tasks/${encodeURIComponent(id)}/check`, { method: "POST", body },
  ),
  uncheckTask: id => request(
    `/api/tasks/${encodeURIComponent(id)}/check`, { method: "DELETE" },
  ),
  submitDay: () => request("/api/tasks/submit", { method: "POST" }),

  // 复盘与仿真
  review: () => request("/api/review"),
  simulate: () => request("/api/experiments/simulate", { method: "POST" }),

  // 小组试用
  trials: () => request("/api/trials"),
  createTrial: body => request("/api/trials", { method: "POST", body }),
  deleteTrial: id => request(`/api/trials/${encodeURIComponent(id)}`, { method: "DELETE" }),

  // 错题本
  mistakes: () => request("/api/mistakes"),
  createMistake: body => request("/api/mistakes", { method: "POST", body }),
  updateMistake: (id, body) => request(`/api/mistakes/${id}`, { method: "PATCH", body }),
  deleteMistake: id => request(`/api/mistakes/${id}`, { method: "DELETE" }),

  // 数据管理
  seedDemo: () => request("/api/demo/seed", { method: "POST" }),
  exportData: () => request("/api/export"),
  resetData: () => request("/api/data", { method: "DELETE" }),
};
