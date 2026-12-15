# 考研学习路径规划系统

基于学习画像的考研备考排程系统：把「学什么」交给画像，把「怎么学」交给图谱，按天滚动生成可执行的学习路径，并根据执行情况自动重规划。

## 演示

![界面演示](docs/demo.gif)

完整录屏（约 9 秒，1440×900）：[docs/demo.mp4](docs/demo.mp4)。画面依次为概览（距初试天数、整体掌握度、各科掌握度）、知识图谱（四级结构 + 先修连线）、路径规划（优先级权重与算法口径）。

## 功能

- **三维画像**：基础属性（目标院校、科目、剩余天数）、能力属性（各科基线掌握度）、行为属性（练习正确率、单题耗时、连续天数）联合建模。
- **四级图谱**：科目 → 章节 → 知识点 → 题型，含先修约束，未达阈值（0.55）的知识点不进入排程。
- **掌握度引擎**：BKT 式知识追踪，先验经逐次作答贝叶斯更新、学习转移后按天指数遗忘，滑移率 / 猜测率 / 学习率随题目难度自适应；与初始测评基线按证据量加权融合（权重 0.30 → 0.66 封顶），并对冷启动结果压低置信度。
- **自适应排程**：在「先修拓扑 + 每日时间预算 + 科目均衡」约束下逐日生成路径，优先级由掌握度、遗忘速度、难度与考频共同决定，带时间预算的搜索在毫秒级返回可行解。
- **抗抖动重规划**：执行偏离、测评偏离、预算不足三类触发器触发重排，保留 2–5 天已定计划，用新旧计划的对称差比例设阈值，变化低于噪声水平即维持原计划。
- **决策支持**：LCG 蒙特卡洛按不同投入策略模拟冲刺分数区间；错题本、模考、复盘四层联动。

## 技术栈

- 后端：FastAPI 0.115、SQLAlchemy 2.0、Pydantic v2、Uvicorn
- 存储：SQLite（`database/kaoyan.db`，首次启动自动建表并写入演示数据）
- 前端：原生 JavaScript 单页应用 + ECharts
- 测试：pytest（冒烟、Schema、前后端契约三套）

## 目录结构

```
backend/
  app/
    main.py            # 应用入口，挂载路由
    models.py          # 用户、画像、科目、知识点、练习、计划等 ORM 模型
    routers/           # auth / data / graph / plans / profile / review / tasks / trials / mistakes
    services/
      mastery.py       # 掌握度引擎：BKT 追踪 + 基线融合 + 置信度
      planner.py       # 排程与重规划
      simulation.py    # 分数区间模拟
      stats.py         # 看板、日历、诊断
    seed_data.py       # 演示数据
  tests/               # 冒烟 / Schema / 前后端契约测试
  run.py               # 开发启动入口
frontend/
  index.html           # 单页界面
  js/                  # app.js / api.js / utils.js
  assets/style.css
database/
  schema.sql           # 建表语句
```

## 快速开始

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate     # Windows
pip install -r requirements.txt
python run.py --port 8000 --reload
```

默认打开 `http://127.0.0.1:8000`，首次启动会自动创建演示账号（用户名 `demo`，密码 `demo1234`）并写入演示画像与知识点数据。前端页面由后端同源托管，也可以直接用浏览器打开 `frontend/index.html`。

## 测试

```bash
cd backend
pytest tests -q
```

## 说明

- 数据库文件（`database/*.db*`）不纳入版本管理，删除后重启会重新生成演示数据。
- 掌握度与排程参数集中在 `backend/app/config.py`（遗忘系数、先修阈值、重规划幅度上限等），便于按科目调参。
