"""行情采集与幂等入库。

幂等性：stock_code + trade_date 唯一，重复执行不产生重复记录。
失败处理：不使用空数据覆盖已有有效数据。
"""

from datetime import date

import pandas as pd

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.collectors.base import BaseDataAdapter
from bank_thermometer.processors.normalizer import normalize_dates, normalize_stock_code
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import DailyPrice
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def _standardize(df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
    """AKShare 原始列（中文）→ 标准列。"""
    col_map = {
        "日期": "trade_date",
        "开盘": "open",
        "最高": "high",
        "最低": "low",
        "收盘": "close",
        "成交量": "volume",
        "成交额": "amount",
    }
    df = df.rename(columns=col_map)
    df = normalize_dates(df, ["trade_date"])
    df["stock_code"] = normalize_stock_code(stock_code)
    return df


def collect_daily_price(
    stock_code: str, start_date: date, end_date: date, adapter: BaseDataAdapter | None = None
) -> int:
    """采集并入库行情，返回新增条数。"""
    stock_code = normalize_stock_code(stock_code)  # 幂等键统一六位口径（审查 #31）
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_daily_price(stock_code, start_date, end_date)
    if raw.empty:
        logger.warning("行情采集为空，跳过入库 %s", stock_code)
        return 0
    df = _standardize(raw, stock_code)
    inserted = 0
    with connection.session_scope() as session:
        existing = {
            (r.stock_code, r.trade_date)
            for r in session.query(DailyPrice.stock_code, DailyPrice.trade_date)
            .filter(
                DailyPrice.stock_code == stock_code,
                DailyPrice.trade_date >= start_date,
                DailyPrice.trade_date <= end_date,
            )
            .all()
        }
        for _, row in df.iterrows():
            trade_date = row.get("trade_date")
            if pd.isna(trade_date) or not start_date <= trade_date <= end_date:
                continue
            if (stock_code, trade_date) in existing:
                continue
            if _num(row.get("close")) is None or float(row["close"]) <= 0:
                raise ValueError(f"无效收盘价 {stock_code} {trade_date}")
            existing.add((stock_code, trade_date))
            session.add(
                DailyPrice(
                    stock_code=stock_code,
                    trade_date=trade_date,
                    open_price=_num(row.get("open")),
                    high_price=_num(row.get("high")),
                    low_price=_num(row.get("low")),
                    close_price=_num(row.get("close")),
                    volume=_num(row.get("volume")),
                    amount=_num(row.get("amount")),
                    adj_factor=_num(row.get("adj_factor")),
                    source=adapter.name,
                )
            )
            inserted += 1
    logger.info("行情入库 %s：%d 条新增", stock_code, inserted)
    return inserted


def _num(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)
