"""REST API 冒烟测试（仅标准库，无额外依赖）。

用法：
    python backend/tests/smoke_test.py --base http://127.0.0.1:8000

覆盖：健康检查、登录、画像读写、图谱、知识点详情与即时练习、
计划生成/查询/重规划、今日任务打卡/撤销/提交、预警、复盘、
小组试用反馈、策略仿真、导出与演示数据。测试账号使用内置 demo，结束时重新载入
演示数据，保证可用于展示。
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from urllib.parse import quote

PASS = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS
    if not condition:
        raise AssertionError(f"FAIL {name} {detail}")
    PASS += 1
    print(f"  ok  {name}")


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.token = ""

    def call(self, method: str, path: str, body: dict | None = None):
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self.base + path, data=payload, method=method
        )
        if payload is not None:
            request.add_header("Content-Type", "application/json")
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            raw = error.read()
            return error.code, json.loads(raw) if raw else None

    def raw(self, path: str):
        """下载文本型文件（ICS / Markdown）并返回内容。"""
        request = urllib.request.Request(self.base + path)
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(request, timeout=120) as response:
            return (
                response.status,
                response.headers.get("Content-Type", ""),
                response.read().decode("utf-8"),
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="demo")
    parser.add_argument("--password", default="demo1234")
    args = parser.parse_args()
    client = Client(args.base)

    print(f"[1] 基础与认证 @ {client.base}")
    status, data = client.call("GET", "/api/health")
    check("health", status == 200 and data.get("ok") is True)

    status, data = client.call(
        "POST", "/api/auth/login",
        {"username": args.username, "password": args.password},
    )
    check("login", status == 200 and data.get("token"), str(data)[:200])
    client.token = data["token"]
    check("login.user", bool(data["user"]["profile"]))

    status, data = client.call("GET", "/api/auth/me")
    check("me", status == 200 and data["user"]["username"] == args.username)

    print("[2] 演示数据与画像")
    status, data = client.call("POST", "/api/demo/seed")
    check("demo/seed", status == 200 and data.get("plan"), str(data)[:200])

    status, dashboard = client.call("GET", "/api/dashboard")
    check("dashboard", status == 200)
    check("dashboard.kpi", {"done", "total", "avgMastery", "streak"} <= set(dashboard["kpi"]))
    check("dashboard.planSummary", bool(dashboard["planSummary"]))
    check("dashboard.graphStats", dashboard["graphStats"]["nodes"] > 100)
    check("dashboard.subjects", len(dashboard["subjects"]) == 4)
    check("dashboard.calendar", len(dashboard.get("calendar", {}).get("cells", [])) >= 90)
    check(
        "dashboard.calendar.levels",
        all(0 <= c["level"] <= 4 for c in dashboard["calendar"]["cells"]),
    )

    status, profile = client.call("GET", "/api/profile")
    check("profile.get", status == 200 and profile["profile"]["dailyMin"] == 360)
    check("profile.dimensions", {"basic", "ability", "behavior"} <= set(profile["dimensions"]))
    check("profile.confidence", "confidence" in profile["dimensions"]["ability"])
    check("profile.modules", bool(profile["subjects"][0]["modules"]))
    check("profile.kt", all("ktMastery" in s for s in profile["subjects"]))
    check("profile.behavior", {"score", "consistency", "recent14"} <= set(profile["behavior"]))
    check("profile.recent14", len(profile["behavior"]["recent14"]) == 14)
    patch = {
        "name": profile["profile"]["name"],
        "school": profile["profile"]["school"],
        "examDate": profile["profile"]["examDate"],
        "dailyMin": 360,
        "targetMastery": 0.78,
        "subjectCap": 55,
    }
    status, updated = client.call("PUT", "/api/profile", patch)
    check("profile.put", status == 200 and updated["profile"]["dailyMin"] == 360)

    print("[3] 知识图谱与即时练习")
    status, graph = client.call("GET", "/api/graph")
    check("graph", status == 200 and len(graph["subjects"]) == 4)
    check("graph.types", graph["stats"]["types"] >= 9)
    first_chapter = graph["subjects"][0]["chapters"][0]
    first_kp = first_chapter["kps"][0]
    check("graph.pre", isinstance(first_kp["pre"], list))
    check("graph.kp.types", bool(first_kp["types"]))

    status, found = client.call("GET", "/api/search?q=" + quote(first_kp["name"][:2]))
    check(
        "search",
        status == 200 and any(x["id"] == first_kp["id"] for x in found["items"]),
    )
    status, found = client.call("GET", "/api/search?q=")
    check("search.empty", status == 200 and found["items"] == [])

    status, detail = client.call("GET", f"/api/knowledge-points/{first_kp['id']}")
    check("knowledge-point", status == 200)
    check("knowledge-point.priority", {"s", "parts", "dur", "pre"} <= set(detail["priority"]))
    check("knowledge-point.estimate", {"baseline", "kt"} <= set(detail))
    check(
        "knowledge-point.explain",
        {"source", "samples", "confidence"} <= set(detail["estimate"]),
    )
    status, practiced = client.call(
        "POST", f"/api/knowledge-points/{first_kp['id']}/practice",
        {"quality": 0.62, "minutes": 20},
    )
    check("practice", status == 200 and 0.0 <= practiced["mastery"] <= 1.0)
    status, detail = client.call("GET", f"/api/knowledge-points/{first_kp['id']}")
    check(
        "knowledge-point.kt",
        status == 200 and 0.0 <= detail["baseline"] <= 1.0 and 0.0 <= detail["kt"] <= 1.0,
    )

    print("[4] 路径生成与重规划")
    status, generated = client.call("POST", "/api/plans/generate")
    check("plans.generate", status == 200 and generated["plan"]["days"], str(generated)[:200])
    check("plans.solveMs", generated["solveMs"] >= 0 and generated["search"]["evals"] > 0)
    plan = generated["plan"]
    check("plans.linkage", len(plan["linkage"]) == 4 and 0.99 <= sum(x["share"] for x in plan["linkage"]) <= 1.01)
    check("plans.days", len(plan["days"]) >= 7)
    check("plans.items", plan["totalItems"] > 0)
    check("plans.utilization", 0 <= plan["utilization"] <= 1)
    check("plans.coverage", 0 <= plan["coverageRate"] <= 1)
    daily_cap = profile["profile"]["dailyMin"]
    subject_cap = profile["profile"]["subjectCap"] / 100
    check("plans.dailyLimit", all(day["load"] <= daily_cap for day in plan["days"]))
    cap_violations = []
    for day in plan["days"]:
        per_subject = {}
        for item in day["items"]:
            per_subject[item["subjectId"]] = per_subject.get(item["subjectId"], 0) + item["minutes"]
        if len([v for v in per_subject.values() if v > 0]) >= 2:
            if max(per_subject.values(), default=0) > daily_cap * subject_cap:
                cap_violations.append(day["date"])
    check("plans.subjectCap", not cap_violations, str(cap_violations[:3]))

    status, current = client.call("GET", "/api/plans/current")
    check("plans.current", status == 200 and current["plan"]["id"] == plan["id"])

    status, replanned = client.call("POST", "/api/plans/replan")
    check("plans.replan", status == 200 and replanned["plan"])
    check("plans.replan.keep", 2 <= replanned["keep"] <= 5)
    check("plans.replan.ratio", 0 <= replanned["changeRatio"] <= 1)
    check(
        "plans.replan.stability",
        {"smoothed", "skipped", "solveMs"} <= set(replanned),
    )
    status, replans = client.call("GET", "/api/replans")
    check("replans", status == 200 and len(replans["replans"]) >= 1)

    status, _, ics = client.raw("/api/plans/export?format=ics")
    check(
        "plans.export.ics",
        status == 200 and "BEGIN:VCALENDAR" in ics and "BEGIN:VEVENT" in ics,
    )
    status, _, markdown = client.raw("/api/plans/export?format=md")
    check(
        "plans.export.md",
        status == 200 and "# 考研学习路径" in markdown and "## " in markdown,
    )

    print("[5] 今日任务")
    status, tasks = client.call("GET", "/api/tasks/today")
    check("tasks.today", status == 200 and isinstance(tasks["items"], list))
    check("tasks.stats", {"doneCount", "planMinutes", "streak", "triggers"} <= set(tasks))
    check("tasks.triggers", "incomplete" in tasks["triggers"])
    tested: set[str] = set()
    if tasks["items"]:
        target = tasks["items"][0]["kpId"]
        tested.add(target)
        status, checked = client.call(
            "POST", f"/api/tasks/{target}/check",
            {"quality": 0.62, "minutes": tasks["items"][0]["minutes"]},
        )
        check("tasks.check", status == 200 and checked["doneCount"] == 1)
        status, unchecked = client.call("DELETE", f"/api/tasks/{target}/check")
        check("tasks.uncheck", status == 200 and unchecked["doneCount"] == 0)
        client.call(
            "POST", f"/api/tasks/{target}/check",
            {"quality": 1.0, "minutes": tasks["items"][0]["minutes"]},
        )
    else:
        print("  --  今日无任务，跳过打卡用例")

    # 自动收录：低分打卡 → 错题本出现 → 撤销打卡 → 自动回滚
    status, mks = client.call("GET", "/api/mistakes")
    open_kp = {x["kpId"] for x in mks["items"] if x["status"] == "open"}
    candidate = next(
        (it for it in tasks["items"] if it["kpId"] not in open_kp and it["kpId"] not in tested),
        None,
    )
    if candidate:
        status, weak_checked = client.call(
            "POST", f"/api/tasks/{candidate['kpId']}/check",
            {"quality": 0.15, "minutes": candidate["minutes"]},
        )
        check("tasks.autoMistake", status == 200 and weak_checked.get("autoMistake") is True)
        status, mks2 = client.call("GET", "/api/mistakes")
        check("mistakes.autoCapture", any(
            x["kpId"] == candidate["kpId"] and x["status"] == "open"
            for x in mks2["items"]
        ))
        client.call("DELETE", f"/api/tasks/{candidate['kpId']}/check")
        status, mks3 = client.call("GET", "/api/mistakes")
        check("mistakes.rollback", not any(
            x["kpId"] == candidate["kpId"] and x["status"] == "open"
            for x in mks3["items"]
        ))
    else:
        print("  --  今日任务均已收录错题，跳过自动收录用例")

    status, submitted = client.call("POST", "/api/tasks/submit")
    check("tasks.submit", status == 200 and "completion" in submitted)

    status, alerts = client.call("GET", "/api/alerts")
    check("alerts", status == 200 and isinstance(alerts["alerts"], list))

    print("[6] 错题本")
    status, mks = client.call("GET", "/api/mistakes")
    check("mistakes.list", status == 200 and {"items", "summary"} <= set(mks))
    check(
        "mistakes.summary",
        {"open", "mastered", "weekNew", "bySubject"} <= set(mks["summary"]),
    )
    second_kp = graph["subjects"][1]["chapters"][0]["kps"][0]
    status, created_mk = client.call("POST", "/api/mistakes", {
        "kpId": second_kp["id"], "reason": "审题偏差", "note": "冒烟测试笔记",
    })
    check(
        "mistakes.create",
        status == 200 and any(x["kpId"] == second_kp["id"] for x in created_mk["items"]),
    )
    mk_id = next(x["id"] for x in created_mk["items"] if x["kpId"] == second_kp["id"])
    status, updated_mk = client.call(
        "PATCH", f"/api/mistakes/{mk_id}", {"status": "mastered", "note": "已复盘"}
    )
    check("mistakes.update", status == 200 and any(
        x["id"] == mk_id and x["status"] == "mastered" and x["note"] == "已复盘"
        for x in updated_mk["items"]
    ))
    status, deleted_mk = client.call("DELETE", f"/api/mistakes/{mk_id}")
    check(
        "mistakes.delete",
        status == 200 and all(x["id"] != mk_id for x in deleted_mk["items"]),
    )

    print("[7] 复盘、仿真与数据")
    status, review = client.call("GET", "/api/review")
    check("review", status == 200 and len(review["history"]) >= 1)
    check("review.subjects", len(review["subjects"]) == 4)
    check("review.trials", "summary" in review["trials"])

    print("[8] 小组试用")
    status, trials = client.call("GET", "/api/trials")
    check("trials.list", status == 200 and "summary" in trials)
    baseline = trials["summary"]["count"]
    status, created = client.call("POST", "/api/trials", {
        "participant": "测试同学", "groupName": "A组", "version": "v2.0",
        "satisfaction": 5, "usability": 4, "workload": 3,
        "completion": 0.8, "masteryGain": 0.1, "comment": "路径清晰，负荷可控",
    })
    check("trials.create", status == 200 and created["summary"]["count"] == baseline + 1)
    check("trials.summary", 0 < created["summary"]["acceptance"] <= 1)
    check("trials.group", bool(created["byGroup"]))
    feedback_id = created["items"][0]["id"]
    status, deleted = client.call("DELETE", f"/api/trials/{feedback_id}")
    check("trials.delete", status == 200 and deleted["summary"]["count"] == baseline)

    status, simulation = client.call("POST", "/api/experiments/simulate")
    check("simulate", status == 200 and len(simulation["sim"]["rows"]) == 3)
    check("simulate.days", simulation["sim"]["days"] >= 20)
    rows = simulation["sim"]["rows"]
    check(
        "simulate.metrics",
        all({"kpcov", "completion", "gain", "cover"} <= set(r) for r in rows),
    )
    check("simulate.kpcov", all(0 <= r["kpcov"] <= 1 for r in rows))
    check("simulate.gain", all(isinstance(r["gain"], (int, float)) for r in rows))

    status, exported = client.call("GET", "/api/export")
    check("export", status == 200 and exported["app"] == "kaoyan-path")
    check("export.plan", bool(exported["plan"]))
    check("export.trials", "summary" in exported["trials"])
    check("export.mistakes", isinstance(exported.get("mistakes"), list))

    status, reseeded = client.call("POST", "/api/demo/seed")
    check("demo/seed.reset", status == 200 and reseeded.get("ok"))

    print(f"\n全部通过：{PASS} 项断言")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
