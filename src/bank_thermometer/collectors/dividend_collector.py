"""分红数据采集。

关键规则：未实施的分红预案不得计入已实现分红（dividend_status 区分）。
"""

import pandas as pd

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.processors.normalizer import normalize_dates, normalize_stock_code
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import DividendHistory
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def collect_dividend_history(stock_code: str, adapter: AkshareAdapter | None = None) -> int:
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_dividend_history(stock_code)
    if raw is None or raw.empty:
        logger.warning("分红采集为空 %s", stock_code)
        return 0
    df = normalize_dates(raw.copy(), ["报告期", "除权除息日", "股权登记日"])
    df["stock_code"] = normalize_stock_code(stock_code)
    inserted = 0
    with connection.session_scope() as session:
        for _, row in df.iterrows():
            fiscal_year = _fiscal_year(row)
            if fiscal_year is None:
                continue
            exists = (
                session.query(DividendHistory)
                .filter(
                    DividendHistory.stock_code == stock_code,
                    DividendHistory.fiscal_year == fiscal_year,
                    DividendHistory.dividend_per_share == _num(row.get("每股收益", None)),
                )
                .one_or_none()
            )
            if exists:
                continue
            session.add(
                DividendHistory(
                    stock_code=stock_code,
                    fiscal_year=fiscal_year,
                    dividend_per_share=_num(row.get("派息比率", None)) or _num(row.get("现金分红-税前", None)),
                    dividend_status=str(row.get("进度", "实施")),
                    source=adapter.name,
                )
            )
            inserted += 1
    logger.info("分红入库 %s：%d 条新增", stock_code, inserted)
    return inserted


def _fiscal_year(row) -> int | None:
    for col in ("报告期", "公告日期"):
        v = row.get(col)
        if v is not None and not pd.isna(v):
            return pd.Timestamp(v).year
    return None


def _num(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)
