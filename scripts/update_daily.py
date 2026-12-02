"""每日增量更新：Tushare 行情 → 百度 PB → 自建股息率。

任一任务失败返回非零退出码，由 bat 停止后续评分。

用法：python scripts/update_daily.py
"""

import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bank_thermometer.collectors.price_collector import collect_daily_price  # noqa: E402
from bank_thermometer.collectors.factory import create_adapter  # noqa: E402
from bank_thermometer.collectors.valuation_collector import collect_valuation  # noqa: E402
from bank_thermometer.collectors.dividend_collector import backfill_dividend_yield  # noqa: E402
from bank_thermometer.collectors.retry import with_retry  # noqa: E402
from bank_thermometer.config.loader import load_banks  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)

# 保留股票间隔，控制 Tushare 和百度请求频次。
REQUEST_INTERVAL_SECONDS = 10


def main() -> int:
    banks = load_banks()["banks"]
    end = date.today()
    start = end - timedelta(days=7)  # 增量窗口，幂等去重保证不重复入库
    price_adapter = create_adapter("daily_price")
    valuation_adapter = create_adapter("valuation")
    failed = []
    logger.info("行情源=%s，估值源=%s", price_adapter.name, valuation_adapter.name)
    for idx, b in enumerate(banks):
        if idx > 0:
            time.sleep(REQUEST_INTERVAL_SECONDS)
        try:
            inserted = with_retry(
                lambda code=b["stock_code"]: collect_daily_price(code, start, end, price_adapter),
                task_name=f"daily_price_{b['stock_code']}",
                backoff_seconds=(60, 180, 300),  # 限流恢复需数分钟，退避过密会延长封禁
            )
            logger.info("%s 新增 %d 条行情", b["stock_name"], inserted)
        except Exception as e:
            # 失败不中断整批任务，保留已入库数据，失败项允许人工重跑
            logger.error("%s 行情更新失败：%s", b["stock_code"], e)
            failed.append(f"{b['stock_code']}:行情")
        # 行情失败仍独立尝试估值；不调用 120 积分无权限的 daily_basic。
        try:
            inserted = with_retry(
                lambda code=b["stock_code"]: collect_valuation(code, start, end, valuation_adapter),
                task_name=f"valuation_{b['stock_code']}",
            )
            updated = backfill_dividend_yield(b["stock_code"])
            logger.info("%s 估值新增 %d 条，股息率回填 %d 天", b["stock_name"], inserted, updated)
        except Exception as e:
            logger.error("%s 估值更新失败：%s", b["stock_code"], e)
            failed.append(f"{b['stock_code']}:估值")
    if failed:
        logger.error("更新未完整完成：%s；保留已入库数据，请补跑后再评分", ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
