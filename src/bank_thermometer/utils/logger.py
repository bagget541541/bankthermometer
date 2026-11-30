"""统一日志：INFO/WARNING/ERROR/CRITICAL 分级，任务失败允许人工重跑。"""

import logging
import sys

from bank_thermometer.config.settings import get_settings


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    level = logging.DEBUG if sys.stdout.isatty() else logging.INFO
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    logger.addHandler(handler)
    logger.setLevel(level)
    return logger


def get_config_summary() -> dict:
    """返回配置摘要字典（不产生日志输出）。"""
    return get_settings()
