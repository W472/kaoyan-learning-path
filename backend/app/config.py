"""全局配置：路径、算法常数与演示账号。"""
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATABASE_DIR = ROOT_DIR / "database"
FRONTEND_DIR = ROOT_DIR / "frontend"

DATABASE_DIR.mkdir(parents=True, exist_ok=True)
DB_FILE = DATABASE_DIR / "kaoyan.db"
DB_URL = f"sqlite:///{DB_FILE.as_posix()}"

# ---- 掌握度估计器 ----
KAPPA = 1.4      # 先验等效题量，冷启动缓解
WK = 1.5         # 难度权重放大系数
DECAY = 0.0045   # 遗忘衰减系数 / 天
TARGET_PASS = 0.55   # 先修解锁阈值
MASTERED = 0.70      # 视为"已掌握"的阈值

# ---- 重规划幅度控制 ----
REPLAN_MIN_KEEP = 2      # 至少保留未来 2 天原安排
REPLAN_MAX_KEEP = 5      # 最多逐步扩大到 5 天，以压低改动幅度
REPLAN_CHANGE_LIMIT = 0.35  # 未来条目调整比例上限
REPLAN_MIN_CHANGE = 0.05    # 低于该幅度视为噪声，维持原计划（调整阈值）

# ---- 会话 ----
SESSION_TTL_DAYS = 7

# ---- 演示账号（首次启动自动创建） ----
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "demo1234"
DEMO_DISPLAY_NAME = "演示用户"

APP_NAME = "考研学习路径规划系统"
APP_VERSION = "2.0.0"
