"""市场周期数据采集：银行指数行情 + 10年期国债收益率。

- 银行指数（399986）行情存入 daily_price（stock_code='399986'），与个股同表复用。
- 10年期国债收益率存入 macro_indicators（indicator_code='CN10Y_YIELD'），小数口径。
"""

from datetime import date

from sqlalchemy import select

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import DailyPrice, MacroIndicators
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)

BANK_INDEX_CODE = "399986"   # 中证银行指数
CN10Y = "CN10Y_YIELD"


def collect_bank_index(adapter: AkshareAdapter | None = None,
                       start: date = date(2020, 1, 1)) -> int:
    """中证银行指数日线 → daily_price（幂等：stock_code + trade_date 唯一）。"""
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_index_daily(
        index_code=BANK_INDEX_CODE, start_date=start, end_date=date.today()
    )
    inserted = 0
    with connection.session_scope() as session:
        existing = {
            r.trade_date for r in session.execute(
                select(DailyPrice.trade_date).where(DailyPrice.stock_code == BANK_INDEX_CODE)
            ).scalars()
        }
        for _, row in raw.iterrows():
            td = pd_to_date(row.get("日期"))
            if td is None or td in existing:
                continue
            session.add(
                DailyPrice(
                    stock_code=BANK_INDEX_CODE,
                    trade_date=td,
                    open_price=_num(row.get("开盘")),
                    high_price=_num(row.get("最高")),
                    low_price=_num(row.get("最低")),
                    close_price=_num(row.get("收盘")),
                    volume=_num(row.get("成交量")),
                    amount=_num(row.get("成交额")),
                    source="akshare:index_em",
                )
            )
            inserted += 1
    logger.info("银行指数入库：%d 条新增", inserted)
    return inserted


def collect_cn10y(adapter: AkshareAdapter | None = None,
                  start: date = date(2020, 1, 1)) -> int:
    """10年期国债收益率 → macro_indicators（% → 小数）。"""
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_cn10y_yield(start_date=start)
    inserted = 0
    with connection.session_scope() as session:
        existing = {
            r.observation_date for r in session.execute(
                select(MacroIndicators.observation_date).where(
                    MacroIndicators.indicator_code == CN10Y
                )
            ).scalars()
        }
        for _, row in raw.iterrows():
            td = pd_to_date(row.get("日期"))
            value = _num(row.get("中国国债收益率10年"))
            if td is None or value is None or td in existing:
                continue
            session.add(
                MacroIndicators(
                    indicator_code=CN10Y,
                    observation_date=td,
                    data_available_date=td,
                    indicator_value=value / 100.0,
                    source="akshare:bond_zh_us_yield_em",
                )
            )
            inserted += 1
    logger.info("10年期国债收益率入库：%d 条新增", inserted)
    return inserted


def pd_to_date(value):
    d = pd_to_datetime_safe(value)
    return None if d is None else d.date()


def pd_to_datetime_safe(value):
    import pandas as pd

    d = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(d) else d


def _num(value) -> float | None:
    import pandas as pd

    if value is None or pd.isna(value):
        return None
    return float(value)
