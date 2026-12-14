"""前端视图契约测试：用真实 API 数据渲染七个视图。

前置条件：
    1. 后端已启动（默认 http://127.0.0.1:8000）；
    2. 本机安装 Node.js（用于执行纯函数视图）。

脚本会登录 demo、载入演示数据，并调用 dashboard/profile/graph/plan/tasks/mistakes/review
七个视图函数；若出现字段缺失导致的异常、undefined、NaN 或 object 插值则失败。
视图只依赖字符串模板，因此无需浏览器即可验证前后端字段契约。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JS_DIR = ROOT / "frontend" / "js"
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def call(method: str, path: str, body: dict | None = None, token: str = ""):
    payload = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(BASE + path, data=payload, method=method)
    if payload is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=240) as response:
        return json.loads(response.read())


def main() -> int:
    if not shutil.which("node"):
        print("未安装 Node.js，跳过前端视图测试")
        return 0

    login = call("POST", "/api/auth/login", {"username": "demo", "password": "demo1234"})
    token = login["token"]
    call("POST", "/api/demo/seed", token=token)
    trial = call("POST", "/api/trials", {
        "participant": "契约测试", "groupName": "A组", "version": "v2.0",
        "satisfaction": 5, "usability": 4, "workload": 3,
        "completion": 0.82, "masteryGain": 0.12, "comment": "任务节奏合理",
    }, token=token)
    trial_id = trial["items"][0]["id"]

    payload = {
        "dashboard": call("GET", "/api/dashboard", token=token),
        "profile": call("GET", "/api/profile", token=token),
        "graph": call("GET", "/api/graph", token=token),
        "plan": call("GET", "/api/plans/current", token=token),
        "tasks": call("GET", "/api/tasks/today", token=token),
        "mistakes": call("GET", "/api/mistakes", token=token),
        "review": call("GET", "/api/review", token=token),
        "sim": call("POST", "/api/experiments/simulate", token=token),
    }

    with tempfile.TemporaryDirectory(prefix="kaoyan-views-") as temp:
        target = Path(temp)
        shutil.copytree(JS_DIR, target / "js")
        (target / "package.json").write_text('{"type":"module"}', encoding="utf-8")
        (target / "payload.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        (target / "test.mjs").write_text(
            """
import fs from "node:fs";
import { dashboardView } from "./js/views/dashboard.js";
import { profileView } from "./js/views/profile.js";
import { graphView } from "./js/views/graph.js";
import { planView } from "./js/views/plan.js";
import { tasksView } from "./js/views/tasks.js";
import { mistakesView } from "./js/views/mistakes.js";
import { reviewView } from "./js/views/review.js";

const p = JSON.parse(fs.readFileSync("./payload.json", "utf8"));
const views = [
  ["dashboard", dashboardView(p.dashboard)],
  ["profile", profileView(p.profile)],
  ["graph", graphView(p.graph, p.graph.subjects[0].id)],
  ["plan", planView(p.profile.profile, p.plan.plan, 7)],
  ["tasks", tasksView(p.tasks)],
  ["mistakes", mistakesView(p.mistakes, { status: "all", subject: "" })],
  ["review", reviewView(p.review, p.sim.sim)],
];
for (const [name, html] of views) {
  if (typeof html !== "string" || html.length < 200) {
    throw new Error(`${name} 视图输出为空`);
  }
  for (const bad of ["undefined", "NaN", "[object Object]"]) {
    if (html.includes(bad)) throw new Error(`${name} 视图中出现 ${bad}`);
  }
  console.log(`  ok  ${name} (${html.length} chars)`);
}
console.log("\\nall views rendered");
""",
            encoding="utf-8",
        )
        result = subprocess.run(
            ["node", "test.mjs"], cwd=target, capture_output=True, text=True
        )
        print(result.stdout, end="")
        if result.returncode != 0:
            print(result.stderr, file=sys.stderr)
            call("DELETE", f"/api/trials/{trial_id}", token=token)
            return 1
    call("DELETE", f"/api/trials/{trial_id}", token=token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
