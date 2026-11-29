import os
from pathlib import Path

from dotenv import load_dotenv

# 自动加载项目根目录 .env（含 TUSHARE_TOKEN 等，不入库）
load_dotenv(Path(__file__).resolve().parents[3] / ".env")


def get_settings() -> dict:
    """从环境变量读取运行配置（.env 由 python-dotenv 加载）。"""
    return {
        "db_host": os.getenv("DB_HOST", "localhost"),
        "db_port": int(os.getenv("DB_PORT", "5432")),
        "db_name": os.getenv("DB_NAME", "bank_thermometer"),
        "db_user": os.getenv("DB_USER", "bank_app"),
        "db_password": os.getenv("DB_PASSWORD", ""),
        # 完整连接串优先（便于 SQLite 回退验证），如 sqlite:///dev.db
        "db_url": os.getenv("DB_URL", ""),
    }
