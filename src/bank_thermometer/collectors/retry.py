"""采集失败重试：3次递增等待（见 configs/data_sources.yaml retry 配置）。"""

import time
from collections.abc import Callable
from typing import TypeVar

from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


def with_retry(func: Callable[[], T], task_name: str,
               max_attempts: int = 3, backoff_seconds: tuple = (5, 15, 45)) -> T:
    """按策略重试；全部失败后抛出最后一次异常，由任务层记录并允许人工重跑。"""
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as e:
            if attempt == max_attempts:
                logger.error("任务 %s 重试 %d 次后失败：%s", task_name, attempt, e)
                raise
            wait = backoff_seconds[attempt - 1] if attempt - 1 < len(backoff_seconds) else backoff_seconds[-1]
            logger.warning("任务 %s 第 %d 次失败（%s），%ds 后重试", task_name, attempt, e, wait)
            time.sleep(wait)
    raise RuntimeError("unreachable")
