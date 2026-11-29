"""数据质量状态服务。"""

from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def get_quality_summary() -> list[dict]:
    try:
        from sqlalchemy import func, select

        from bank_thermometer.repositories import connection
        from bank_thermometer.repositories.models import (
            BankUniverse,
            DailyPrice,
            DividendHistory,
            FinancialReport,
            Valuation,
        )

        with connection.session_scope() as session:
            def count(model, date_col):
                return session.scalar(
                    select(func.count(), func.max(date_col)).where(model.stock_code.isnot(None))
                )

            price_stat = session.execute(
                select(func.count(), func.max(DailyPrice.trade_date))
            ).one()
            val_stat = session.execute(
                select(func.count(), func.max(Valuation.trade_date))
            ).one()
            fin_stat = session.execute(
                select(func.count(), func.max(FinancialReport.announcement_date))
            ).one()
            div_stat = session.execute(
                select(func.count(), func.max(DividendHistory.payment_date))
            ).one()
            banks = session.scalar(select(func.count(BankUniverse.stock_code))) or 0

            return [
                {"数据集": "银行研究池", "记录数": banks, "最新日期": "—"},
                {"数据集": "日行情", "记录数": price_stat[0], "最新日期": str(price_stat[1] or "—")},
                {"数据集": "估值", "记录数": val_stat[0], "最新日期": str(val_stat[1] or "—")},
                {"数据集": "财务报告", "记录数": fin_stat[0], "最新日期": str(fin_stat[1] or "—")},
                {"数据集": "分红历史", "记录数": div_stat[0], "最新日期": str(div_stat[1] or "—")},
            ]
    except Exception as e:
        logger.warning("数据质量状态不可用：%s", e)
        return [{"数据集": "数据库不可用", "记录数": 0, "最新日期": str(e)[:50]}]
