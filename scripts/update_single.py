"""按配置数据源执行单只股票行情增量更新（先验证一只，再跑全量）。

用法：
    python scripts/update_single.py            # 默认更新 600036
    python scripts/update_single.py 601398     # 指定股票代码
    python scripts/update_single.py 601398 30  # 指定回看天数（默认 7）

与 update_daily.py 的区别：只更新行情、只试一次、不自动重试。
默认使用 Tushare；失败直接退出，不自动回退东方财富。
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bank_thermometer.collectors.price_collector import collect_daily_price  # noqa: E402
from bank_thermometer.collectors.factory import create_adapter  # noqa: E402
from bank_thermometer.config.loader import load_banks  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)


def main() -> None:
    code = sys.argv[1] if len(sys.argv) > 1 else "600036"
    lookback_days = int(sys.argv[2]) if len(sys.argv) > 2 else 7

    banks = load_banks()["banks"]
    matched = next((b for b in banks if b["stock_code"] == code), None)
    name = matched["stock_name"] if matched else code

    end = date.today()
    start = end - timedelta(days=lookback_days)

    logger.info("开始更新 %s(%s) 最近 %d 天行情（仅尝试 1 次，不自动重试）...", name, code, lookback_days)
    try:
        adapter = create_adapter("daily_price")
        logger.info("行情源=%s", adapter.name)
        inserted = collect_daily_price(code, start, end, adapter)
    except Exception as e:
        logger.error("%s 行情更新失败：%s", code, e)
        logger.error("请检查配置数据源的网络、Token 和接口权限；不会自动回退东方财富。")
        sys.exit(1)
    logger.info("%s(%s) 新增 %d 条行情。验证通过后可运行 每日更新.bat 执行全量。", name, code, inserted)


if __name__ == "__main__":
    main()
