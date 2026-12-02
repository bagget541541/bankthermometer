"""估值增量采集；只新增有效 PB，保留已有历史数据。"""

from datetime import date

import pandas as pd

from bank_thermometer.collectors.base import BaseDataAdapter
from bank_thermometer.collectors.price_collector import _num
from bank_thermometer.processors.normalizer import normalize_dates, normalize_stock_code
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import Valuation


def collect_valuation(
    stock_code: str, start_date: date, end_date: date, adapter: BaseDataAdapter
) -> int:
    stock_code = normalize_stock_code(stock_code)
    raw = adapter.get_valuation(stock_code, start_date, end_date)
    if raw is None or raw.empty:
        raise ValueError(f"估值数据为空 {stock_code}")
    if not {"trade_date", "pb"}.issubset(raw.columns):
        raise ValueError(f"估值缺少日期或 PB 列 {stock_code}")
    df = normalize_dates(raw.copy(), ["trade_date"])
    inserted = 0
    with connection.session_scope() as session:
        existing = {
            r.trade_date for r in session.query(Valuation.trade_date).filter(
                Valuation.stock_code == stock_code,
                Valuation.trade_date >= start_date,
                Valuation.trade_date <= end_date,
            ).all()
        }
        for _, row in df.iterrows():
            td = row["trade_date"]
            pb = _num(row.get("pb"))
            if pd.isna(td) or not start_date <= td <= end_date:
                continue
            if td in existing or pb is None or pb <= 0:
                continue
            session.add(Valuation(
                stock_code=stock_code, trade_date=td, pb=pb,
                pe=_num(row.get("pe")), source=adapter.name,
                # 股息率由已实施分红明细自建，避免混入百度百分数口径。
            ))
            existing.add(td)
            inserted += 1
    return inserted
