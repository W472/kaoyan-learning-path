"""校验 database/schema.sql 与 SQLAlchemy 模型是否一致。

用法：
    python backend/tests/schema_test.py

在内存 SQLite 中执行 schema.sql，比较表集合与显式索引集合，
再执行 PRAGMA foreign_key_check 确认外键定义可用。
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.models import Base  # noqa: E402

SCHEMA = ROOT / "database" / "schema.sql"


def main() -> int:
    sql = SCHEMA.read_text(encoding="utf-8")
    connection = sqlite3.connect(":memory:")
    connection.executescript(sql)

    actual_tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    expected_tables = set(Base.metadata.tables)
    missing = expected_tables - actual_tables
    extra = actual_tables - expected_tables
    assert not missing, f"schema.sql 缺少表：{sorted(missing)}"
    assert not extra, f"schema.sql 多出表：{sorted(extra)}"
    print(f"ok tables ({len(actual_tables)})")

    actual_indexes = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'"
        )
    }
    expected_indexes = {
        index.name
        for table in Base.metadata.tables.values()
        for index in table.indexes
    }
    missing = expected_indexes - actual_indexes
    assert not missing, f"schema.sql 缺少索引：{sorted(missing)}"
    print(f"ok indexes ({len(actual_indexes)})")

    connection.execute("PRAGMA foreign_key_check")
    print("ok foreign keys")

    # 关键列抽查：掌握度事件表与计划表
    practice_cols = {
        row[1] for row in connection.execute("PRAGMA table_info(practice_records)")
    }
    assert {"quality", "weight", "minutes", "source", "practiced_on"} <= practice_cols
    plan_cols = {
        row[1] for row in connection.execute("PRAGMA table_info(plan_items)")
    }
    assert {"kp_id", "minutes", "task_type", "score", "round_no"} <= plan_cols
    question_cols = {
        row[1] for row in connection.execute("PRAGMA table_info(question_types)")
    }
    assert {"code", "name", "sort"} <= question_cols
    link_cols = {
        row[1] for row in connection.execute("PRAGMA table_info(kp_question_types)")
    }
    assert {"kp_id", "type_code"} <= link_cols
    trial_cols = {
        row[1] for row in connection.execute("PRAGMA table_info(trial_feedback)")
    }
    assert {
        "participant", "group_name", "version", "satisfaction", "usability",
        "workload", "completion", "mastery_gain", "comment",
    } <= trial_cols
    print("ok columns")

    connection.close()
    print("\nschema.sql 与 ORM 模型一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
