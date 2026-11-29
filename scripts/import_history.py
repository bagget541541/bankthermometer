"""导入试点银行历史数据：行情 + 估值（最小 MVP 范围）。

用法：
    python scripts/import_history.py                 # 默认 SQLite dev.db
    DB_URL=postgresql+psycopg2://... python scripts/import_history.py
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bank_thermometer.collectors.financial_collector import (
    collect_bank_indicators,
    collect_financial_report,
)
from bank_thermometer.collectors.price_collector import collect_daily_price  # noqa: E402
from bank_thermometer.collectors.retry import with_retry  # noqa: E402
from bank_thermometer.config.loader import load_banks  # noqa: E402
from bank_thermometer.repositories import connection  # noqa: E402
from bank_thermometer.repositories.models import Valuation  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)
YEARS_BACK = 5


def import_valuation(stock_code: str) -> int:
    """AKShare 乐咕乐股个股指标：pe / pb / 股息率（口径以接口返回为准）。

    幂等：stock_code + trade_date 唯一，冲突跳过。
    """
    import pandas as pd

    from bank_thermometer.collectors.akshare_adapter import AkshareAdapter

    adapter = AkshareAdapter()
    raw = adapter.get_valuation(stock_code)
    if raw is None or raw.empty:
        logger.warning("估值数据为空 %s", stock_code)
        return 0
    col_map = {"trade_date": "trade_date", "pe": "pe", "pb": "pb",
               "dv_ratio": "dividend_yield", "total_mv": "market_cap"}
    df = raw.rename(columns={k: v for k, v in col_map.items() if k in raw.columns})
    if "trade_date" in df.columns:
        df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce").dt.date
    inserted = 0
    with connection.session_scope() as session:
        existing = {
            r.trade_date
            for r in session.query(Valuation.trade_date)
            .filter(Valuation.stock_code == stock_code)
            .all()
        }
        for _, row in df.iterrows():
            td = row.get("trade_date")
            if td is None or td in existing:
                continue
            session.add(
                Valuation(
                    stock_code=stock_code,
                    trade_date=td,
                    pb=_num(row.get("pb")),
                    pe=_num(row.get("pe")),
                    market_cap=_num(row.get("market_cap")),
                    dividend_yield=_num(row.get("dividend_yield")),
                    source="akshare",
                )
            )
            inserted += 1
    logger.info("估值入库 %s：%d 条新增", stock_code, inserted)
    return inserted


def _num(value) -> float | None:
    import pandas as pd

    if value is None or pd.isna(value):
        return None
    return float(value)


def main() -> None:
    banks = {b["stock_code"]: b for b in load_banks()["banks"]}
    end = date.today()
    start = end - timedelta(days=YEARS_BACK * 365)
    for code in banks:
        name = banks.get(code, {}).get("stock_name", code)
        try:
            inserted = with_retry(
                lambda c=code: collect_daily_price(c, start, end),
                task_name=f"price_{code}",
            )
            logger.info("%s(%s) 行情新增 %d 条", name, code, inserted)
        except Exception as e:
            logger.error("%s 行情导入失败：%s", code, e)
            continue
        try:
            with_retry(lambda c=code: import_valuation(c), task_name=f"valuation_{code}")
        except Exception as e:
            logger.error("%s 估值导入失败：%s", code, e)
        try:
            with_retry(
                lambda c=code: collect_financial_report(c, start_year="2020"),
                task_name=f"financial_{code}",
            )
            collect_bank_indicators(code)
        except Exception as e:
            logger.error("%s 财务指标导入失败：%s", code, e)


if __name__ == "__main__":
    main()
