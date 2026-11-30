"""总览服务：首页数据组装。数据库不可用时返回空结构而非报错中断。"""

from bank_thermometer.services.cache import cache_data
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)

RISK_LABELS = {
    "NORMAL": "正常",
    "WATCH": "重点关注",
    "HIGH": "高风险",
    "DATA_INVALID": "数据不完整",
}


def _risk_label(risk_level: str | None) -> str:
    return RISK_LABELS.get(risk_level or "", risk_level or "")


@cache_data
def get_overview() -> dict:
    try:
        from bank_thermometer.domain.enums import action_label
        from bank_thermometer.repositories import connection
        from bank_thermometer.repositories.models import (
            BankScore,
            BankUniverse,
            InvestmentSignal,
        )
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

            # 每家银行取最新建议
            sig_subq = (
                select(
                    InvestmentSignal.stock_code,
                    func.max(InvestmentSignal.signal_date).label("latest"),
                )
                .group_by(InvestmentSignal.stock_code)
                .subquery()
            )
            signals = session.execute(
                select(InvestmentSignal).join(
                    sig_subq,
                    (InvestmentSignal.stock_code == sig_subq.c.stock_code)
                    & (InvestmentSignal.signal_date == sig_subq.c.latest),
                )
            ).scalars().all()
            sig_map = {s.stock_code: s for s in signals}

            # 投资状态中文映射（原误用风险等级标签，审查 #13）
            STATUS_LABELS = {
                "HIGH_ATTRACTIVE": "高吸引力",
                "ATTRACTIVE": "有吸引力",
                "NEUTRAL": "中性",
                "WEAK": "偏弱",
                "LOW_ATTRACTIVE": "低吸引力",
                "NO_RECOMMENDATION": "暂不评估",
            }

            def _position_range(sig) -> str:
                if sig is None or sig.suggested_position_min is None:
                    return "—"
                lo = float(sig.suggested_position_min)
                hi = float(sig.suggested_position_max) if sig.suggested_position_max is not None else lo
                return f"{lo:.0%}~{hi:.0%}"

            # 投资状态取 InvestmentSignal.investment_status（与投资建议同源），
            # 无信号时回退为“—”而非误用风险等级
            latest = [
                {
                    "代码": r.BankScore.stock_code,
                    "名称": r.stock_name,
                    "综合评分": float(r.BankScore.total_score or 0),
                    "投资状态": (
                        STATUS_LABELS.get(sig_map[r.BankScore.stock_code].investment_status or "", "—")
                        if r.BankScore.stock_code in sig_map else "—"
                    ),
                    "投资建议": action_label(
                        sig_map[r.BankScore.stock_code].recommended_action
                    ) if r.BankScore.stock_code in sig_map else "暂不形成建议",
                    "仓位区间": _position_range(sig_map.get(r.BankScore.stock_code)),
                    "模型版本": r.BankScore.model_version,
                }
                for r in rows
            ]
            # 预警计数用原始风险等级；吸引力/中性阈值读配置（审查 #17）
            from bank_thermometer.config.loader import load_scoring
            thresholds = load_scoring()["thresholds"]
            raw_levels = {r.BankScore.stock_code: r.BankScore.risk_level for r in rows}
            attractive = sum(1 for r in latest if r["综合评分"] >= thresholds["attractive"])
            neutral = sum(
                1 for r in latest if thresholds["weak"] <= r["综合评分"] < thresholds["attractive"]
            )
            risk_alert = sum(1 for v in raw_levels.values() if v in ("HIGH", "DATA_INVALID"))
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
