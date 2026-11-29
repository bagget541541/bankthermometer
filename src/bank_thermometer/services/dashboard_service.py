"""总览服务：首页数据组装。数据库不可用时返回空结构而非报错中断。"""

from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def get_overview() -> dict:
    try:
        from bank_thermometer.repositories import connection
        from bank_thermometer.repositories.models import BankScore, BankUniverse
        from sqlalchemy import func, select

        with connection.session_scope() as session:
            total = session.scalar(select(func.count(BankUniverse.stock_code))) or 0

            # 每家银行取最新 score_date 的综合评分
            subq = (
                select(
                    BankScore.stock_code,
                    func.max(BankScore.score_date).label("latest"),
                )
                .group_by(BankScore.stock_code)
                .subquery()
            )
            rows = session.execute(
                select(BankScore, BankUniverse.stock_name)
                .join(
                    subq,
                    (BankScore.stock_code == subq.c.stock_code)
                    & (BankScore.score_date == subq.c.latest),
                )
                .join(BankUniverse, BankUniverse.stock_code == BankScore.stock_code)
                .order_by(BankScore.total_score.desc())
            ).all()

            latest = [
                {
                    "代码": r.BankScore.stock_code,
                    "名称": r.stock_name,
                    "综合评分": float(r.BankScore.total_score or 0),
                    "投资状态": r.BankScore.risk_level or "",
                    "模型版本": r.BankScore.model_version,
                }
                for r in rows
            ]
            attractive = sum(1 for r in latest if r["综合评分"] >= 75)
            neutral = sum(1 for r in latest if 45 <= r["综合评分"] < 75)
            risk_alert = sum(1 for r in latest if r["投资状态"] in ("HIGH", "DATA_INVALID"))
            return {
                "total_banks": total,
                "attractive_count": attractive,
                "neutral_count": neutral,
                "risk_alert_count": risk_alert,
                "latest_scores": latest,
            }
    except Exception as e:
        logger.warning("总览数据不可用：%s", e)
        return {
            "total_banks": 0,
            "attractive_count": 0,
            "neutral_count": 0,
            "risk_alert_count": 0,
            "latest_scores": [],
        }
