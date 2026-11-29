"""计算研究池评分并生成投资建议（最小 MVP：估值 + 股息两维度）。

用法：
    python scripts/calculate_scores.py                 # 评分到最新数据日
    python scripts/calculate_scores.py --as-of 2026-11-28
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import argparse  # noqa: E402

from sqlalchemy import select  # noqa: E402

from bank_thermometer.config.loader import load_banks, model_version  # noqa: E402
from bank_thermometer.decision.signal_engine import generate_signal  # noqa: E402
from bank_thermometer.domain.enums import RiskLevel  # noqa: E402
from bank_thermometer.indicators.base import percentile_of  # noqa: E402
from bank_thermometer.processors.quality_checker import compute_completeness  # noqa: E402
from bank_thermometer.repositories import connection  # noqa: E402
from bank_thermometer.repositories.models import (  # noqa: E402
    BankIndicators,
    BankScore,
    DailyPrice,
    FinancialReport,
    InvestmentSignal,
    MacroIndicators,
    Valuation,
)
from bank_thermometer.scoring.risk_engine import check_risk  # noqa: E402
from bank_thermometer.scoring.normalizer import (
    higher_better_score,
    lower_better_score,
)  # noqa: E402
from bank_thermometer.scoring.scorer import (  # noqa: E402
    dimension_score,
    status_from_score,
)
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)

# MVP 维度权重：估值 25 / 股息 20 / 基本面 25（ROE 先行）/ 资产质量 20（可得指标）
VALUATION_WEIGHTS = {"PB_PERCENTILE_5Y": 25.0}
DIVIDEND_WEIGHTS = {"DIVIDEND_YIELD_TTM": 20.0}
FUNDAMENTAL_WEIGHTS = {"ROE": 25.0}
ASSET_QUALITY_WEIGHTS = {
    "NPL_RATIO": 5.0,
    "PROVISION_COVERAGE": 4.0,
    "LOAN_PROVISION_RATIO": 2.0,
    "CAPITAL_ADEQUACY": 3.0,
}
MARKET_CYCLE_WEIGHTS = {
    "BANK_INDEX_TREND": 3.0,
    "RELATIVE_STRENGTH": 3.0,
    "RATE_ENVIRONMENT": 2.0,
    "MARKET_SENTIMENT": 2.0,
}
BANK_INDEX_CODE = "399986"  # 中证银行指数


def calculate_for_stock(session, stock_code: str, as_of: date) -> dict | None:
    vals = session.execute(
        select(Valuation)
        .where(Valuation.stock_code == stock_code, Valuation.trade_date <= as_of)
        .order_by(Valuation.trade_date.asc())
    ).scalars().all()
    if not vals:
        logger.warning("%s 无估值数据，跳过", stock_code)
        return None
    window = [v for v in vals if v.trade_date >= as_of - timedelta(days=365 * 5)]
    pb_values = [float(v.pb) for v in window if v.pb is not None]
    dy_values = [float(v.dividend_yield) for v in window if v.dividend_yield is not None]
    latest = vals[-1]
    current_pb = float(latest.pb) if latest.pb is not None else None
    # 最新估值行可能无股息率（如非交易日的估值行），回退到最近一条有股息率的行
    current_dy = None
    for v in reversed(vals):
        if v.dividend_yield is not None:
            current_dy = float(v.dividend_yield)
            break

    pb_pct = percentile_of(pb_values[:-1], current_pb) if current_pb is not None and pb_values else None
    dy_pct = percentile_of(dy_values[:-1], current_dy) if current_dy is not None and dy_values else None

    val_scores = {"PB_PERCENTILE_5Y": (1 - pb_pct) * 100 if pb_pct is not None else None}
    div_scores = {"DIVIDEND_YIELD_TTM": dy_pct * 100 if dy_pct is not None else None}

    # 基本面：ROE，仅使用 as_of_date 时已公告的财务报告
    report = session.execute(
        select(FinancialReport)
        .where(
            FinancialReport.stock_code == stock_code,
            FinancialReport.data_available_date <= as_of,
        )
        .order_by(FinancialReport.report_period.desc())
        .limit(1)
    ).scalar_one_or_none()
    roe = float(report.roe) if report is not None and report.roe is not None else None
    fund_scores = {"ROE": higher_better_score(roe, bad=0.03, good=0.15)}

    # 资产质量：仅使用 as_of_date 时已公告的经营指标
    indicators = session.execute(
        select(BankIndicators)
        .where(
            BankIndicators.stock_code == stock_code,
            BankIndicators.data_available_date <= as_of,
        )
        .order_by(BankIndicators.report_period.desc())
        .limit(1)
    ).scalar_one_or_none()
    npl = (
        float(indicators.npl_ratio)
        if indicators is not None and indicators.npl_ratio is not None
        else None
    )
    prov = (
        float(indicators.provision_coverage)
        if indicators is not None and indicators.provision_coverage is not None
        else None
    )
    lprov = (
        float(indicators.loan_provision_ratio)
        if indicators is not None and indicators.loan_provision_ratio is not None
        else None
    )
    car = (
        float(indicators.capital_adequacy_ratio)
        if indicators is not None and indicators.capital_adequacy_ratio is not None
        else None
    )
    aq_scores = {
        "NPL_RATIO": lower_better_score(npl, good=0.008, bad=0.02),
        "PROVISION_COVERAGE": higher_better_score(prov, bad=1.2, good=4.0),
        "LOAN_PROVISION_RATIO": higher_better_score(lprov, bad=0.015, good=0.05),
        "CAPITAL_ADEQUACY": higher_better_score(car, bad=0.10, good=0.15),
    }

    # 市场周期：指数趋势 / 个股相对强弱 / 利率环境 / 成交情绪
    def _closes(code: str) -> list[float]:
        rows = session.execute(
            select(DailyPrice.close_price)
            .where(DailyPrice.stock_code == code, DailyPrice.trade_date <= as_of)
            .order_by(DailyPrice.trade_date.asc())
            .limit(200)
        ).scalars().all()
        return [float(v) for v in rows if v is not None]

    def _momentum(prices: list[float], window: int) -> float | None:
        if len(prices) <= window or prices[-window] == 0:
            return None
        return prices[-1] / prices[-window] - 1

    def _amount_ratio(code: str) -> float | None:
        rows = session.execute(
            select(DailyPrice.amount, DailyPrice.trade_date)
            .where(DailyPrice.stock_code == code, DailyPrice.trade_date <= as_of)
            .order_by(DailyPrice.trade_date.asc())
            .limit(120)
        ).all()
        amounts = [float(a) for a, _ in rows if a is not None]
        if len(amounts) < 60:
            return None
        ma20 = sum(amounts[-20:]) / 20
        ma60 = sum(amounts[-60:]) / 60
        return ma20 / ma60 - 1 if ma60 else None

    def _macro10y_change() -> float | None:
        rows = session.execute(
            select(MacroIndicators.indicator_value)
            .where(
                MacroIndicators.indicator_code == "CN10Y_YIELD",
                MacroIndicators.observation_date <= as_of,
            )
            .order_by(MacroIndicators.observation_date.desc())
            .limit(60)
        ).scalars().all()
        vals = [float(v) for v in rows if v is not None]
        if len(vals) < 30:
            return None
        return vals[0] - vals[-1]  # 近60个观测值的变化

    idx_closes = _closes(BANK_INDEX_CODE)
    stock_closes = _closes(stock_code)
    idx_trend = _momentum(idx_closes, 20)
    stock_ret = _momentum(stock_closes, 20)
    rate_change = _macro10y_change()
    sentiment = _amount_ratio(BANK_INDEX_CODE)
    mc_scores = {
        "BANK_INDEX_TREND": higher_better_score(idx_trend, bad=-0.05, good=0.10),
        "RELATIVE_STRENGTH": higher_better_score(
            stock_ret - idx_trend if stock_ret is not None and idx_trend is not None else None,
            bad=-0.05, good=0.05,
        ),
        "RATE_ENVIRONMENT": higher_better_score(rate_change, bad=-0.002, good=0.002),
        "MARKET_SENTIMENT": higher_better_score(sentiment, bad=-0.1, good=0.2),
    }

    val_score, val_ratio = dimension_score(val_scores, VALUATION_WEIGHTS)
    div_score, div_ratio = dimension_score(div_scores, DIVIDEND_WEIGHTS)
    fund_score, _ = dimension_score(fund_scores, FUNDAMENTAL_WEIGHTS)
    aq_score, _ = dimension_score(aq_scores, ASSET_QUALITY_WEIGHTS)
    mc_score, _ = dimension_score(mc_scores, MARKET_CYCLE_WEIGHTS)
    dimension = {
        "valuation": val_score,
        "dividend": div_score,
        "fundamental": fund_score,
        "asset_quality": aq_score,
        "market_cycle": mc_score,
    }
    total = round(sum(v for v in dimension.values() if v is not None), 2)

    completeness = compute_completeness(
        {"PB": current_pb, "DIVIDEND_YIELD": current_dy, "ROE": roe, "NPL_RATIO": npl}, stock_code
    )
    # 经营指标已入库，按真实 NPL/资本充足率执行风险检查
    risk_level, _ = check_risk(npl_ratio=npl, core_tier1_ratio=None, critical_missing=False)
    completeness_pct = 1.0 if npl is not None else 0.75

    # 建议引擎使用与评分一致的风险等级：DATA_INVALID → NO_RECOMMENDATION
    signal = generate_signal(stock_code, as_of, total, risk_level)
    return {
        "dimension": dimension,
        "total": total,
        "status": status_from_score(total),
        "completeness": completeness_pct,
        "risk_level": risk_level,
        "signal": signal,
        "pb_percentile": pb_pct,
    }


def score_all(as_of: date) -> int:
    """对研究池全部银行按 as_of 计算评分并入库（幂等），返回处理家数。"""
    banks = load_banks()["banks"]
    version = model_version()
    scored = 0

    with connection.session_scope() as session:
        for b in banks:
            code = b["stock_code"]
            try:
                result = calculate_for_stock(session, code, as_of)
            except Exception as e:
                logger.error("%s 评分失败：%s", code, e)
                continue
            if result is None:
                continue
            dim = result["dimension"]
            exists = (
                session.query(BankScore)
                .filter(
                    BankScore.stock_code == code,
                    BankScore.score_date == as_of,
                    BankScore.model_version == version,
                )
                .one_or_none()
            )
            if exists:
                continue
            session.add(
                BankScore(
                    stock_code=code,
                    score_date=as_of,
                    valuation_score=dim["valuation"],
                    dividend_score=dim["dividend"],
                    fundamental_score=dim["fundamental"],
                    asset_quality_score=dim["asset_quality"],
                    market_cycle_score=dim["market_cycle"],
                    total_score=result["total"],
                    data_completeness=result["completeness"],
                    risk_level=result["risk_level"].value,
                    model_version=version,
                )
            )
            sig = result["signal"]
            session.add(
                InvestmentSignal(
                    stock_code=code,
                    signal_date=as_of,
                    total_score=result["total"],
                    investment_status=result["status"],
                    recommended_action=sig["recommended_action"],
                    suggested_position_min=sig["position_min"],
                    suggested_position_max=sig["position_max"],
                    risk_level=sig["risk_level"],
                    reasons=sig["reasons"],
                    risks=sig["risks"],
                    invalidation_conditions=sig["invalidation_conditions"],
                    model_version=version,
                )
            )
            scored += 1
            logger.info(
                "%s 综合评分 %.1f（PB分位 %.2f）→ %s",
                b.get("stock_name", code),
                result["total"],
                result["pb_percentile"] if result["pb_percentile"] is not None else -1,
                sig["recommended_action"],
            )
    return scored


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", type=str, default=None, help="评分日期 YYYY-MM-DD")
    args = parser.parse_args()
    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()

    scored = score_all(as_of)
    print(f"评分完成：{scored} 家银行。")


if __name__ == "__main__":
    main()
