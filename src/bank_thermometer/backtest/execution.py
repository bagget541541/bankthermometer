"""历史时点数据访问：所有历史查询必须经过此接口，禁止未来数据泄漏（见工程设计 13.4）。

get_data_as_of(stock_code, as_of_date) 统一入口。
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_thermometer.repositories.models import (
    BankIndicators,
    FinancialReport,
    Valuation,
)


def get_financial_as_of(session: Session, stock_code: str, as_of_date: date):
    """返回 as_of_date 时点已公告的最新财务报告（含更正版本按 data_version 取最高）。"""
    return session.execute(
        select(FinancialReport)
        .where(
            FinancialReport.stock_code == stock_code,
            FinancialReport.data_available_date <= as_of_date,
        )
        .order_by(
            FinancialReport.report_period.desc(),
            FinancialReport.data_version.desc(),
        )
        .limit(1)
    ).scalar_one_or_none()


def get_indicators_as_of(session: Session, stock_code: str, as_of_date: date):
    return session.execute(
        select(BankIndicators)
        .where(
            BankIndicators.stock_code == stock_code,
            BankIndicators.data_available_date <= as_of_date,
        )
        .order_by(BankIndicators.report_period.desc())
        .limit(1)
    ).scalar_one_or_none()


def get_valuation_as_of(session: Session, stock_code: str, as_of_date: date, years: int = 0):
    """截至 as_of_date 的估值序列（years>0 时回溯多年）。"""
    stmt = (
        select(Valuation)
        .where(Valuation.stock_code == stock_code, Valuation.trade_date <= as_of_date)
        .order_by(Valuation.trade_date.asc())
    )
    if years > 0:
        from datetime import timedelta

        start = as_of_date - timedelta(days=years * 365)
        stmt = stmt.where(Valuation.trade_date >= start)
    return session.execute(stmt.limit(5000)).scalars().all()


def assert_no_lookahead(announcement_date: date, as_of_date: date) -> None:
    """校验：公告日期晚于评分日期的数据不得使用（验收测试二）。"""
    if announcement_date > as_of_date:
        raise ValueError(f"未来数据泄漏：公告日 {announcement_date} 晚于评分日 {as_of_date}")
