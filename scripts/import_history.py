"""导入试点银行历史数据：行情 + 估值（最小 MVP 范围）。

用法：
    python scripts/import_history.py                 # 默认 SQLite dev.db
    DB_URL=postgresql+psycopg2://... python scripts/import_history.py
"""

import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import select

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


def import_tushare_dividend(stock_code: str) -> tuple[int, int]:
    """Tushare 补充：分红历史 + 每日股息率回填（免费 token 可用接口）。

    返回 (分红新增条数, 股息率回填条数)。
    """
    import os

    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        os.environ.pop(k, None)
    os.environ["NO_PROXY"] = "*"
    token = os.getenv("TUSHARE_TOKEN", "")
    if not token:
        logger.warning("未配置 TUSHARE_TOKEN，跳过 Tushare 补充采集 %s", stock_code)
        return 0, 0

    from bank_thermometer.collectors.tushare_adapter import TushareAdapter
    from bank_thermometer.repositories.models import DividendHistory, Valuation

    adapter = TushareAdapter(token)

    # 分红历史：免费频次 1次/小时，失败不阻塞股息率回填，下次运行幂等补齐
    div_inserted = 0
    try:
        raw = adapter.get_dividend_history(stock_code)
    except Exception as e:
        logger.warning("%s 分红接口频次受限，跳过本次（%s）", stock_code, str(e)[:50])
        raw = None
    with connection.session_scope() as session:
        if raw is not None and not raw.empty:
            existing = {
                (r.stock_code, r.fiscal_year, r.dividend_status)
                for r in session.execute(
                    select(DividendHistory).filter(DividendHistory.stock_code == stock_code)
                ).scalars()
            }
            for _, row in raw.iterrows():
                end_date = pd.to_datetime(row.get("end_date"), errors="coerce")
                if pd.isna(end_date):
                    continue
                fiscal_year = end_date.year
                status = str(row.get("div_proc") or "")
                if (stock_code, fiscal_year, status) in existing:
                    continue
                session.add(
                    DividendHistory(
                        stock_code=stock_code,
                        fiscal_year=fiscal_year,
                        dividend_per_share=_num(row.get("cash_div")),
                        dividend_status=status,
                        record_date=_date_or_none(row.get("record_date")),
                        ex_dividend_date=_date_or_none(row.get("ex_date")),
                        payment_date=_date_or_none(row.get("pay_date")),
                        source="tushare",
                    )
                )
                div_inserted += 1

    # 回填估值表缺失的股息率（dv_ttm）
    yield_updated = 0
    with connection.session_scope() as session:
        daily = adapter.get_valuation(
            stock_code, date(2020, 1, 1), date.today()
        )
        for _, row in daily.iterrows():
            dy = _num(row.get("dividend_yield"))
            if dy is None:
                continue
            td = pd.to_datetime(row.get("trade_date"), errors="coerce").date()
            updated = (
                session.query(Valuation)
                .filter(
                    Valuation.stock_code == stock_code,
                    Valuation.trade_date == td,
                    Valuation.dividend_yield.is_(None),
                )
                .update({"dividend_yield": dy})
            )
            yield_updated += updated
    logger.info("Tushare 补充 %s：分红 %d 条新增，股息率回填 %d 天", stock_code, div_inserted, yield_updated)
    return div_inserted, yield_updated


def _date_or_none(value):
    import pandas as pd

    d = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(d) else d.date()


def main() -> None:
    banks = {b["stock_code"]: b for b in load_banks()["banks"]}
    end = date.today()
    start = end - timedelta(days=YEARS_BACK * 365)
    for idx, code in enumerate(banks):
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
        try:
            if idx > 0:
                time.sleep(65)  # Tushare 免费档 daily_basic 限 1 次/分钟
            import_tushare_dividend(code)
        except Exception as e:
            logger.error("%s Tushare 补充采集失败：%s", code, e)


if __name__ == "__main__":
    main()
