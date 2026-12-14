-- ============================================================
-- 考研学习路径规划系统 · SQLite 数据库结构（与 SQLAlchemy 模型一致）
-- 版本：v2.0
-- 说明：
--   1. 应用启动时由 backend/app/main.py 自动建表并写入知识图谱种子数据，
--      本文件用于手工建库、审阅表结构或迁移到其他数据库时参考。
--   2. SQLite 需开启外键约束（应用连接池已执行 PRAGMA foreign_keys=ON）。
--   3. JSON 列在 SQLite 中以 TEXT 存储，应用层使用 SQLAlchemy JSON 类型读写。
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- 1. 用户与认证
-- ------------------------------------------------------------

-- 用户账号：密码使用 PBKDF2-SHA256（20 万次迭代）存储
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER      NOT NULL,
    username      VARCHAR(64)  NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    display_name  VARCHAR(64)  NOT NULL,
    created_at    DATETIME     NOT NULL,
    PRIMARY KEY (id)
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username);

-- 服务端会话：Bearer Token（7 天有效），登出时删除
CREATE TABLE IF NOT EXISTS user_sessions (
    token      VARCHAR(64) NOT NULL,
    user_id    INTEGER     NOT NULL,
    created_at DATETIME    NOT NULL,
    expires_at DATETIME    NOT NULL,
    PRIMARY KEY (token),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_user_sessions_user_id ON user_sessions (user_id);

-- ------------------------------------------------------------
-- 2. 学习画像
-- ------------------------------------------------------------

-- 三维画像中的基础/能力/行为参数，一条画像对应一个用户
CREATE TABLE IF NOT EXISTS profiles (
    id             INTEGER      NOT NULL,
    user_id        INTEGER      NOT NULL,
    name           VARCHAR(64)  NOT NULL,
    school         VARCHAR(128) NOT NULL,
    major          VARCHAR(128) NOT NULL,
    combo          VARCHAR(128) NOT NULL,
    exam_date      DATE         NOT NULL,
    daily_min      INTEGER      NOT NULL DEFAULT 360,
    rest_day       INTEGER      NOT NULL DEFAULT 0,
    target_mastery FLOAT        NOT NULL DEFAULT 0.78,
    horizon        INTEGER      NOT NULL DEFAULT 60,
    subject_cap    INTEGER      NOT NULL DEFAULT 55,
    weights        JSON         NOT NULL,
    baseline       JSON         NOT NULL,
    updated_at     DATETIME     NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_profiles_user_id ON profiles (user_id);

-- ------------------------------------------------------------
-- 3. 知识图谱：科目 → 章节 → 知识点 → 题型
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS subjects (
    id    VARCHAR(16) NOT NULL,
    name  VARCHAR(64) NOT NULL,
    short VARCHAR(32) NOT NULL,
    color VARCHAR(16) NOT NULL,
    soft  VARCHAR(16) NOT NULL,
    base  FLOAT       NOT NULL,
    sort  INTEGER     NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS chapters (
    id         VARCHAR(24)  NOT NULL,
    subject_id VARCHAR(16)  NOT NULL,
    name       VARCHAR(128) NOT NULL,
    group_name VARCHAR(64)  NOT NULL,
    sort       INTEGER      NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY (subject_id) REFERENCES subjects (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_chapters_subject_id ON chapters (subject_id);

CREATE TABLE IF NOT EXISTS knowledge_points (
    id          VARCHAR(32)  NOT NULL,
    chapter_id  VARCHAR(24)  NOT NULL,
    name        VARCHAR(160) NOT NULL,
    difficulty  FLOAT        NOT NULL,
    frequency   FLOAT        NOT NULL,
    types       VARCHAR(32)  NOT NULL DEFAULT '',
    sort        INTEGER      NOT NULL DEFAULT 0,
    order_index INTEGER      NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    FOREIGN KEY (chapter_id) REFERENCES chapters (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_knowledge_points_chapter_id ON knowledge_points (chapter_id);
CREATE INDEX IF NOT EXISTS ix_knowledge_points_order_index ON knowledge_points (order_index);

-- 第四级：题型节点，以及知识点—题型多对多关联
CREATE TABLE IF NOT EXISTS question_types (
    code VARCHAR(8)  NOT NULL,
    name VARCHAR(32) NOT NULL,
    sort INTEGER     NOT NULL,
    PRIMARY KEY (code)
);

CREATE TABLE IF NOT EXISTS kp_question_types (
    id        INTEGER     NOT NULL,
    kp_id     VARCHAR(32) NOT NULL,
    type_code VARCHAR(8)  NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_kp_type UNIQUE (kp_id, type_code),
    FOREIGN KEY (kp_id)     REFERENCES knowledge_points (id) ON DELETE CASCADE,
    FOREIGN KEY (type_code) REFERENCES question_types (code) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_kp_question_types_kp_id     ON kp_question_types (kp_id);
CREATE INDEX IF NOT EXISTS ix_kp_question_types_type_code ON kp_question_types (type_code);

-- 先修依赖边：kp_id 依赖 pre_id，构成 DAG
CREATE TABLE IF NOT EXISTS prerequisites (
    id     INTEGER     NOT NULL,
    kp_id  VARCHAR(32) NOT NULL,
    pre_id VARCHAR(32) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_prerequisite UNIQUE (kp_id, pre_id),
    FOREIGN KEY (kp_id)  REFERENCES knowledge_points (id) ON DELETE CASCADE,
    FOREIGN KEY (pre_id) REFERENCES knowledge_points (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_prerequisites_kp_id  ON prerequisites (kp_id);
CREATE INDEX IF NOT EXISTS ix_prerequisites_pre_id ON prerequisites (pre_id);

-- ------------------------------------------------------------
-- 4. 练习事件与每日打卡
-- ------------------------------------------------------------

-- 一次练习事件；掌握度由事件聚合计算，删除事件即可精确回滚
CREATE TABLE IF NOT EXISTS practice_records (
    id           INTEGER     NOT NULL,
    user_id      INTEGER     NOT NULL,
    kp_id        VARCHAR(32) NOT NULL,
    quality      FLOAT       NOT NULL,
    weight       FLOAT       NOT NULL,
    minutes      INTEGER     NOT NULL DEFAULT 25,
    correct      BOOLEAN     NOT NULL DEFAULT 0,
    source       VARCHAR(16) NOT NULL DEFAULT 'task',
    practiced_on DATE        NOT NULL,
    created_at   DATETIME    NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (kp_id)   REFERENCES knowledge_points (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_practice_user_kp   ON practice_records (user_id, kp_id);
CREATE INDEX IF NOT EXISTS ix_practice_user_day  ON practice_records (user_id, practiced_on);
CREATE INDEX IF NOT EXISTS ix_practice_records_practiced_on
    ON practice_records (practiced_on);

-- 今日任务打卡：同一天同一知识点只允许一条，撤销时连同练习事件一起删除
CREATE TABLE IF NOT EXISTS task_checks (
    id         INTEGER     NOT NULL,
    user_id    INTEGER     NOT NULL,
    check_date DATE        NOT NULL,
    kp_id      VARCHAR(32) NOT NULL,
    quality    FLOAT       NOT NULL,
    minutes    INTEGER     NOT NULL DEFAULT 25,
    record_id  INTEGER,
    created_at DATETIME    NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_check_day_kp UNIQUE (user_id, check_date, kp_id),
    FOREIGN KEY (user_id)   REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (kp_id)     REFERENCES knowledge_points (id) ON DELETE CASCADE,
    FOREIGN KEY (record_id) REFERENCES practice_records (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_task_checks_check_date ON task_checks (check_date);

-- ------------------------------------------------------------
-- 5. 学习路径：滚动窗口计划
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS plans (
    id             INTEGER     NOT NULL,
    user_id        INTEGER     NOT NULL,
    status         VARCHAR(12) NOT NULL DEFAULT 'active',
    created_at     DATE        NOT NULL,
    horizon        INTEGER     NOT NULL,
    target_mastery FLOAT       NOT NULL,
    left_count     INTEGER     NOT NULL DEFAULT 0,
    covered_count  INTEGER     NOT NULL DEFAULT 0,
    total_items    INTEGER     NOT NULL DEFAULT 0,
    total_min      INTEGER     NOT NULL DEFAULT 0,
    sprint_days    INTEGER     NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_plans_user_id ON plans (user_id);

CREATE TABLE IF NOT EXISTS plan_days (
    id        INTEGER  NOT NULL,
    plan_id   INTEGER  NOT NULL,
    date      DATE     NOT NULL,
    day_index INTEGER  NOT NULL,
    load_min  INTEGER  NOT NULL DEFAULT 0,
    sprint    BOOLEAN  NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    CONSTRAINT uq_plan_day UNIQUE (plan_id, date),
    FOREIGN KEY (plan_id) REFERENCES plans (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_plan_days_plan_id ON plan_days (plan_id);
CREATE INDEX IF NOT EXISTS ix_plan_days_date    ON plan_days (date);

CREATE TABLE IF NOT EXISTS plan_items (
    id          INTEGER     NOT NULL,
    plan_day_id INTEGER     NOT NULL,
    kp_id       VARCHAR(32) NOT NULL,
    minutes     INTEGER     NOT NULL,
    task_type   VARCHAR(8)  NOT NULL,
    score       FLOAT       NOT NULL DEFAULT 0,
    round_no    INTEGER     NOT NULL DEFAULT 1,
    sort        INTEGER     NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    FOREIGN KEY (plan_day_id) REFERENCES plan_days (id) ON DELETE CASCADE,
    FOREIGN KEY (kp_id)       REFERENCES knowledge_points (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_plan_items_plan_day_id ON plan_items (plan_day_id);

-- ------------------------------------------------------------
-- 6. 每日快照与重规划日志
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS daily_history (
    id           INTEGER  NOT NULL,
    user_id      INTEGER  NOT NULL,
    history_date DATE     NOT NULL,
    avg_mastery  FLOAT    NOT NULL DEFAULT 0,
    completion   FLOAT    NOT NULL DEFAULT 0,
    minutes      INTEGER  NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    CONSTRAINT uq_history_day UNIQUE (user_id, history_date),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_daily_history_user_id ON daily_history (user_id);

CREATE TABLE IF NOT EXISTS replan_logs (
    id         INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    at         DATE    NOT NULL,
    reason     TEXT    NOT NULL,
    keep_days  INTEGER NOT NULL DEFAULT 2,
    changed    INTEGER NOT NULL DEFAULT 0,
    total      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_replan_logs_user_id ON replan_logs (user_id);

-- ------------------------------------------------------------
-- 7. 小组试用验收
-- ------------------------------------------------------------

-- 每条记录代表一名试用者的评分与学习结果，可按小组/版本做 A/B 汇总
CREATE TABLE IF NOT EXISTS trial_feedback (
    id           INTEGER      NOT NULL,
    user_id      INTEGER      NOT NULL,
    participant  VARCHAR(64)  NOT NULL,
    group_name   VARCHAR(32)  NOT NULL DEFAULT 'A组',
    version      VARCHAR(32)  NOT NULL DEFAULT 'v2.0',
    satisfaction INTEGER      NOT NULL DEFAULT 4,
    usability    INTEGER      NOT NULL DEFAULT 4,
    workload     INTEGER      NOT NULL DEFAULT 3,
    completion   FLOAT        NOT NULL DEFAULT 0,
    mastery_gain FLOAT        NOT NULL DEFAULT 0,
    comment      TEXT         NOT NULL DEFAULT '',
    created_at   DATETIME     NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_trial_feedback_user_id ON trial_feedback (user_id);

-- ------------------------------------------------------------
-- 8. 错题本（低质量作答自动收录与复盘闭环）
-- ------------------------------------------------------------

-- source: manual / task / graph；status: open / mastered
CREATE TABLE IF NOT EXISTS mistake_notes (
    id         INTEGER     NOT NULL,
    user_id    INTEGER     NOT NULL,
    kp_id      VARCHAR(32) NOT NULL,
    reason     VARCHAR(32) NOT NULL DEFAULT '概念不清',
    note       TEXT        NOT NULL DEFAULT '',
    status     VARCHAR(12) NOT NULL DEFAULT 'open',
    source     VARCHAR(16) NOT NULL DEFAULT 'manual',
    created_at DATETIME    NOT NULL,
    updated_at DATETIME    NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (kp_id) REFERENCES knowledge_points (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_mistake_user_status ON mistake_notes (user_id, status);
CREATE INDEX IF NOT EXISTS ix_mistake_user_kp ON mistake_notes (user_id, kp_id);

-- ============================================================
-- 初始化顺序建议：
--   1. 启动后端（uvicorn app.main:app）自动建表并写入知识图谱 + demo 账号；
--   2. 或手工执行本文件后，再运行 backend 的 initialize_database() 填充图谱。
-- 演示账号：demo / demo1234（首次启动自动创建，画像默认 372 天考期）。
-- ============================================================
