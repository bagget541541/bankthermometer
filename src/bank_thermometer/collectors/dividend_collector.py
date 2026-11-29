"""分红数据采集与滚动股息率自建。

关键规则：未实施的分红预案不得计入已实现分红（dividend_status 区分）。
滚动股息率 = 近12个月已实施每股现金分红 / 当日收盘价（自建口径，基于 dividend_history）。
"""

import re
from datetime import date, timedelta

import pandas as pd

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.processors.normalizer import normalize_stock_code
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import DailyPrice, DividendHistory, Valuation
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)

IMPLEMENTED = "实施"


def collect_dividend_history(stock_code: str, adapter: AkshareAdapter | None = None) -> int:
    """采集分红明细（AKShare stock_fhps_detail_em）并入库。

    幂等：stock_code + fiscal_year + dividend_status 唯一。
    """
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_dividend_history(stock_code)
    if raw is None or raw.empty:
        logger.warning("分红采集为空 %s", stock_code)
        return 0

    inserted = 0
    with connection.session_scope() as session:
        # 幂等键与唯一约束一致：已实施分红按除权除息日；无除息日的预案按 (年度, 状态)
        existing = {
            (r.stock_code, r.ex_dividend_date) if r.ex_dividend_date is not None
            else (r.stock_code, "预案", r.fiscal_year, r.dividend_status)
            for r in session.execute(
                select_dividends(session, stock_code)
            ).scalars()
        }
        for _, row in raw.iterrows():
            period = _date_or_none(row.get("报告期"))
            if period is None:
                continue
            fiscal_year = period.year
            status = str(row.get("方案进度") or "")
            per_share = _parse_per_share(row.get("现金分红-现金分红比例"))
            ex_date = _date_or_none(row.get("除权除息日"))
            key = (
                (stock_code, ex_date) if ex_date is not None
                else (stock_code, "预案", fiscal_year, status)
            )
            if key in existing:
                continue
            existing.add(key)
            session.add(
                DividendHistory(
                    stock_code=stock_code,
                    fiscal_year=fiscal_year,
                    dividend_per_share=per_share,
                    dividend_status=status,
                    record_date=_date_or_none(row.get("股权登记日")),
                    ex_dividend_date=ex_date,
                    payment_date=None,
                    source=f"{adapter.name}:fhps_detail_em",
                )
            )
            inserted += 1
    logger.info("分红入库 %s：%d 条新增", stock_code, inserted)
    return inserted


def select_dividends(session, stock_code: str):
    from sqlalchemy import select

    return select(DividendHistory).filter(DividendHistory.stock_code == stock_code)


def _parse_per_share(ratio_10) -> float | None:
    """'10派10.03元(含税)' → 每股 1.003 元。数值列单位为每10股派现。"""
    if ratio_10 is None or pd.isna(ratio_10):
        return None
    try:
        return float(ratio_10) / 10.0
    except (TypeError, ValueError):
        m = re.search(r"派([\d.]+)", str(ratio_10))
        return float(m.group(1)) / 10.0 if m else None


def _date_or_none(value):
    d = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(d) else d.date()


def backfill_dividend_yield(stock_code: str) -> int:
    """自建滚动股息率：近12个月已实施每股现金分红 / 当日收盘价，回填估值表。

    只计已实施分红（除权除息日为依据）；未实施预案不计入。
    """
    with connection.session_scope() as session:
        dividends = session.execute(
            select_dividends(session, stock_code)
        ).scalars().all()
        implemented = [
            (d.ex_dividend_date, float(d.dividend_per_share))
            for d in dividends
            if d.dividend_status and IMPLEMENTED in d.dividend_status
            and d.ex_dividend_date is not None and d.dividend_per_share is not None
        ]
        valuations = session.execute(
            select_valuations(session, stock_code)
        ).scalars().all()
        prices = {p.trade_date: float(p.close_price) for p in
                  session.execute(
                      select_daily_prices(session, stock_code)
                  ).scalars().all()}

        updated = 0
        for v in valuations:
            if v.dividend_yield is not None or v.trade_date not in prices:
                continue
            ttm = sum(
                dps for ex_date, dps in implemented
                if ex_date is not None and v.trade_date - timedelta(days=365) <= ex_date <= v.trade_date
            )
            if ttm <= 0:
                continue
            v.dividend_yield = ttm / prices[v.trade_date]
            updated += 1
    logger.info("股息率回填 %s：%d 天", stock_code, updated)
    return updated


def select_valuations(session, stock_code: str):
    from sqlalchemy import select

    return select(Valuation).filter(Valuation.stock_code == stock_code)


def select_daily_prices(session, stock_code: str):
    from sqlalchemy import select

    return select(DailyPrice).filter(DailyPrice.stock_code == stock_code)


def backfill_all(stock_codes: list[str]) -> None:
    for code in stock_codes:
        try:
            collect_dividend_history(code)
            backfill_dividend_yield(code)
        except Exception as e:
            logger.error("%s 分红/股息率处理失败：%s", code, e)
