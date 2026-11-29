"""每日增量更新：行情 → 估值 → 质量检查 → 评分 → 建议 → 快照。

用法：python scripts/update_daily.py
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bank_thermometer.collectors.price_collector import collect_daily_price  # noqa: E402
from bank_thermometer.collectors.retry import with_retry  # noqa: E402
from bank_thermometer.config.loader import load_banks  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)


def main() -> None:
    banks = load_banks()["banks"]
    end = date.today()
    start = end - timedelta(days=7)  # 增量窗口，幂等去重保证不重复入库
    for b in banks:
        try:
            inserted = with_retry(
                lambda code=b["stock_code"]: collect_daily_price(code, start, end),
                task_name=f"daily_price_{b['stock_code']}",
            )
            logger.info("%s 新增 %d 条行情", b["stock_name"], inserted)
        except Exception as e:
            # 失败不中断整批任务，保留已入库数据，失败项允许人工重跑
            logger.error("%s 行情更新失败：%s", b["stock_code"], e)


if __name__ == "__main__":
    main()
