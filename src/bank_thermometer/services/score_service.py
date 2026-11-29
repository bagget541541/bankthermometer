"""温度计页面服务：研究池五维评分表。"""

from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def get_thermometer_table() -> list[dict]:
    try:
        from sqlalchemy import func, select

        from bank_thermometer.repositories import connection
        from bank_thermometer.repositories.models import BankScore, BankUniverse

        with connection.session_scope() as session:
            subq = (
                select(BankScore.stock_code, func.max(BankScore.score_date).label("latest"))
                .group_by(BankScore.stock_code)
                .subquery()
            )
            rows = session.execute(
                select(BankScore, BankUniverse)
                .join(subq, (BankScore.stock_code == subq.c.stock_code)
                      & (BankScore.score_date == subq.c.latest))
                .join(BankUniverse, BankUniverse.stock_code == BankScore.stock_code)
            ).all()
            return [
                {
                    "代码": r.BankScore.stock_code,
                    "名称": r.BankUniverse.stock_name,
                    "综合评分": float(r.BankScore.total_score or 0),
                    "估值评分": float(r.BankScore.valuation_score or 0),
                    "股息评分": float(r.BankScore.dividend_score or 0),
                    "基本面评分": float(r.BankScore.fundamental_score or 0),
                    "资产质量评分": float(r.BankScore.asset_quality_score or 0),
                    "市场周期评分": float(r.BankScore.market_cycle_score or 0),
                    "风险等级": r.BankScore.risk_level or "",
                    "数据完整度": f"{float(r.BankScore.data_completeness or 0):.0%}",
                }
                for r in rows
            ]
    except Exception as e:
        logger.warning("温度计数据不可用：%s", e)
        return []
