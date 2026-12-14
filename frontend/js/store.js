/* 全局状态缓存：页面切换时按需重新拉取 */
export const store = {
  user: null,
  dashboard: null,
  profile: null,
  graph: null,
  plan: null,
  tasks: null,
  review: null,
  mistakes: null,
  sim: null,
  hasPlan: false,
  graphSub: "math",
  planDays: 7,
  mistakeFilter: { status: "all", subject: "" },

  clearData() {
    this.dashboard = null;
    this.profile = null;
    this.graph = null;
    this.plan = null;
    this.tasks = null;
    this.review = null;
    this.mistakes = null;
  },

  reset() {
    this.clearData();
    this.user = null;
    this.sim = null;
    this.hasPlan = false;
    this.graphSub = "math";
    this.planDays = 7;
    this.mistakeFilter = { status: "all", subject: "" };
  },
};
