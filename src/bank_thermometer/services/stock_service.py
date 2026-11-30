"""个股详情服务：估值曲线、股息、基本面数据组装。"""

from bank_thermometer.services.cache import cache_data
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


@cache_data
def get_stock_detail(stock_code: str) -> dict | None:
    try:
        from sqlalchemy import select

        from bank_thermometer.domain.enums import action_label
        from bank_thermometer.repositories import connection
        from bank_thermometer.repositories.models import (
            BankIndicators,
            BankScore,
            DailyPrice,
            DividendHistory,
            InvestmentSignal,
            Valuation,
        )

        with connection.session_scope() as session:
            price = session.execute(
                select(DailyPrice)
                .where(DailyPrice.stock_code == stock_code)
                .order_by(DailyPrice.trade_date.desc())
                .limit(1)
            ).scalar_one_or_none()
            if price is None:
                return None

            valuations = session.execute(
                select(Valuation)
                .where(Valuation.stock_code == stock_code)
                .order_by(Valuation.trade_date.asc())
                .limit(1300)
            ).scalars().all()

            latest = session.execute(
                select(Valuation)
                .where(Valuation.stock_code == stock_code)
                .order_by(Valuation.trade_date.desc())
                .limit(1)
            ).scalar_one_or_none()

            dividends = session.execute(
                select(DividendHistory)
                .where(DividendHistory.stock_code == stock_code)
                .order_by(DividendHistory.fiscal_year.desc())
                .limit(10)
            ).scalars().all()

            indicators = session.execute(
                select(BankIndicators)
                .where(BankIndicators.stock_code == stock_code)
                .order_by(BankIndicators.report_period.desc())
                .limit(8)
            ).scalars().all()

            signal = session.execute(
                select(InvestmentSignal)
                .where(InvestmentSignal.stock_code == stock_code)
                .order_by(InvestmentSignal.signal_date.desc())
                .limit(1)
            ).scalar_one_or_none()

            detail = {
                "close": float(price.close_price or 0),
                "signal": {
                    "建议动作": action_label(signal.recommended_action),
                    "总评分": float(signal.total_score) if signal.total_score is not None else "—",
                    "建议原因": signal.reasons or [],
                    "风险提示": signal.risks or [],
                    "失效条件": signal.invalidation_conditions or [],
                    "建议日期": str(signal.signal_date),
                } if signal is not None else None,
                "pb": float(latest.pb) if latest and latest.pb else "—",
                "dividend_yield": f"{float(latest.dividend_yield):.2%}" if latest and latest.dividend_yield else "—",
                "pb_percentile": "见评分明细",
                "dividends": [
                    {"年度": d.fiscal_year, "每股分红": float(d.dividend_per_share or 0), "状态": d.dividend_status}
                    for d in dividends
                ],
                "fundamentals": [
                    {
                        "报告期": i.report_period,
                        "净息差": float(i.nim) if i.nim else None,
                        "不良贷款率": float(i.npl_ratio) if i.npl_ratio else None,
                        "拨备覆盖率": float(i.provision_coverage) if i.provision_coverage else None,
                        "核心一级资本充足率": float(i.core_tier1_ratio) if i.core_tier1_ratio else None,
                    }
                    for i in indicators
                ],
            }
            if valuations:
                import plotly.graph_objects as go

                # 先过滤 pb 非空的点，再用同一列表生成 x/y，避免长度不等
                points = [(v.trade_date, float(v.pb)) for v in valuations if v.pb]
                if points:
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(
                        x=[d for d, _ in points],
                        y=[p for _, p in points],
                        mode="lines", name="PB",
                    ))
                    fig.update_layout(title="PB历史走势", height=350)
                    detail["pb_chart"] = fig
            return detail
    except Exception as e:
        logger.warning("个股详情不可用 %s：%s", stock_code, e)
        return None
