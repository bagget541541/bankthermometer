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

from bank_thermometer.config.loader import load_banks, load_indicators, model_version  # noqa: E402
from bank_thermometer.decision.signal_engine import generate_signal  # noqa: E402
from bank_thermometer.domain.enums import RiskLevel  # noqa: E402
from bank_thermometer.indicators.base import percentile_of  # noqa: E402
from bank_thermometer.processors.quality_checker import compute_completeness  # noqa: E402
from bank_thermometer.repositories import connection  # noqa: E402
from bank_thermometer.repositories.models import (  # noqa: E402
    BankIndicators,
    BankScore,
    BankUniverse,
    DailyPrice,
    DividendHistory,
    FinancialReport,
    IndicatorResults,
    InvestmentSignal,
    MacroIndicators,
    Valuation,
)
from bank_thermometer.scoring.risk_engine import check_risk  # noqa: E402
from bank_thermometer.scoring.normalizer import (
    higher_better_score,
    lower_better_score,
    pb_percentile_score,
)  # noqa: E402
from bank_thermometer.scoring.scorer import (  # noqa: E402
    dimension_score,
    status_from_score,
)
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)


def _weights_from_config(dimension: str) -> dict[str, float]:
    """从 configs/indicators.yaml 读取维度内子指标权重（配置驱动，代码不硬编码）。"""
    dims = load_indicators()["dimensions"]
    return {i["code"]: float(i["weight"]) for i in dims[dimension]["indicators"]}


# 维度权重：估值 25 / 股息 20 / 基本面 25（盈利质量 15 + 经营增长 10）/ 资产质量 20 / 市场周期 10
# 权重来源：configs/indicators.yaml（改权重请改配置，不要改这里）
VALUATION_WEIGHTS = _weights_from_config("valuation")
DIVIDEND_WEIGHTS = _weights_from_config("dividend")
FUNDAMENTAL_WEIGHTS = _weights_from_config("fundamental")
ASSET_QUALITY_WEIGHTS = _weights_from_config("asset_quality")
MARKET_CYCLE_WEIGHTS = _weights_from_config("market_cycle")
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

    # 股息四项：TTM股息率 / 股息率分位 / 分红连续性 / 风险溢价
    # 连续性与溢价基于分红明细（含中期分红，按除权除息日归属）
    div_rows = session.execute(
        select(DividendHistory).where(DividendHistory.stock_code == stock_code)
    ).scalars().all()

    # TTM 股息率：近12个月已实施每股现金分红 / as_of 前最新收盘价
    # 与 dividend_detail_service 完全同口径（含中期分红，按除权除息日归属），
    # 不再使用估值表回填值，保证评分与明细页展示一致。
    latest_close = session.execute(
        select(DailyPrice.close_price)
        .where(
            DailyPrice.stock_code == stock_code,
            DailyPrice.trade_date <= as_of,
            DailyPrice.close_price.isnot(None),
        )
        .order_by(DailyPrice.trade_date.desc())
        .limit(1)
    ).scalar_one_or_none()
    implemented_rows = [
        r for r in div_rows
        if r.dividend_status and "实施" in r.dividend_status
        and r.ex_dividend_date is not None and r.dividend_per_share is not None
        and r.ex_dividend_date <= as_of
    ]
    ttm_dps = sum(
        float(r.dividend_per_share) for r in implemented_rows
        if as_of - timedelta(days=365) <= r.ex_dividend_date <= as_of
    )
    if latest_close is not None and ttm_dps > 0:
        current_dy = ttm_dps / float(latest_close)

    # 股息率五年分位：样本序列用同一 TTM 口径回算（审查 #14）
    # 对估值窗口内每个交易日，按"该日前12个月已实施分红 / 该日收盘价"计算，
    # 与 current_dy 完全同口径；排除 as_of 当日，避免当前值留在样本中。
    impl_sorted = sorted(implemented_rows, key=lambda r: r.ex_dividend_date)
    close_map = dict(
        session.execute(
            select(DailyPrice.trade_date, DailyPrice.close_price)
            .where(
                DailyPrice.stock_code == stock_code,
                DailyPrice.trade_date <= as_of,
                DailyPrice.close_price.isnot(None),
            )
            .order_by(DailyPrice.trade_date.asc())
        ).all()
    )
    dy_series: list[float] = []
    for v in window:
        td = v.trade_date
        if td >= as_of or td not in close_map or close_map[td] is None:
            continue
        dps = sum(
            float(r.dividend_per_share) for r in impl_sorted
            if td - timedelta(days=365) <= r.ex_dividend_date <= td
        )
        if dps > 0:
            dy_series.append(dps / float(close_map[td]))
    dy_pct = (
        percentile_of(dy_series, current_dy)
        if current_dy is not None and len(dy_series) >= 30
        else None
    )
    impl_years = {
        int(r.fiscal_year)
        for r in div_rows
        if r.dividend_status
        and "实施" in r.dividend_status
        and r.ex_dividend_date is not None
        and r.ex_dividend_date <= as_of
        and r.ex_dividend_date >= as_of - timedelta(days=365 * 5)
    }
    # 稳定性 = 窗口内实施分红的年份数 / 窗口覆盖的自然年数，封顶 1.0
    # （除息日滚动 5 年窗口可能横跨 6 个自然年，分母按实际覆盖年份数计）
    year_span = len({as_of.year - i for i in range(5)}) if impl_years else 0
    if impl_years:
        year_span = max({int(y) for y in impl_years}) - min({int(y) for y in impl_years}) + 1
        year_span = max(year_span, len(impl_years))
    continuity = min(len(impl_years) / year_span, 1.0) if div_rows and year_span else None

    cn10y = session.execute(
        select(MacroIndicators.indicator_value)
        .where(
            MacroIndicators.indicator_code == "CN10Y_YIELD",
            MacroIndicators.observation_date <= as_of,
        )
        .order_by(MacroIndicators.observation_date.desc())
        .limit(1)
    ).scalar_one_or_none()
    premium = (
        current_dy - float(cn10y)
        if current_dy is not None and cn10y is not None
        else None
    )

    div_scores = {
        "DIVIDEND_YIELD_TTM": higher_better_score(current_dy, bad=0.02, good=0.06),
        "DIVIDEND_YIELD_PERCENTILE_5Y": dy_pct * 100 if dy_pct is not None else None,
        "DIVIDEND_CONTINUITY": continuity * 100 if continuity is not None else None,
        "DIVIDEND_RISK_PREMIUM": higher_better_score(premium, bad=-0.01, good=0.03),
    }

    # 基本面：盈利质量（ROE）+ 经营增长（归母净利润同比，仅使用 as_of_date 时已公告报告）
    reports = session.execute(
        select(FinancialReport)
        .where(
            FinancialReport.stock_code == stock_code,
            FinancialReport.data_available_date <= as_of,
        )
        .order_by(FinancialReport.report_period.desc(), FinancialReport.data_version.desc())
        .limit(16)
    ).scalars().all()
    # 每个报告期只保留 data_version 最大的一行（排除更正/重述旧版本，审查 #8）
    _seen: set = set()
    reports = [r for r in reports if not (r.report_period in _seen or _seen.add(r.report_period))][:8]
    roe = float(reports[0].roe) if reports and reports[0].roe is not None else None
    profit_growth = None
    if reports:
        latest_r = reports[0]
        if latest_r.net_profit is None:
            pass  # 最新报告净利润缺失，PROFIT_GROWTH 置空（审查 #5）
        else:
            for r in reports[1:]:
                # 同比基期须与最新报告期相差恰好一年，避免拿同一期的不同版本相除（审查 #8）
                if (
                    (latest_r.report_period.year - r.report_period.year) == 1
                    and latest_r.report_period.month == r.report_period.month
                    and r.net_profit is not None
                    and float(r.net_profit) != 0
                ):
                    profit_growth = float(latest_r.net_profit) / float(r.net_profit) - 1
                    break

    # 阶段二新增：同业可比PB分位与PB-ROE估值安全边际
    # 获取银行类型（股份制银行归一组，城商行/农商行归一组或同业对比）
    target_bank = session.execute(
        select(BankUniverse).where(BankUniverse.stock_code == stock_code)
    ).scalar_one_or_none()
    bank_type = target_bank.bank_type if target_bank else None

    # 获取同类银行最新有效 PB 字典
    peer_codes = session.execute(
        select(BankUniverse.stock_code).where(
            BankUniverse.is_active == True,  # noqa: E712
            (BankUniverse.bank_type == bank_type) if bank_type in ("JOINT_STOCK", "CITY_COMMERCIAL") else True,
        )
    ).scalars().all()

    peer_pbs = {}
    for p_code in peer_codes:
        p_val = session.execute(
            select(Valuation.pb)
            .where(Valuation.stock_code == p_code, Valuation.trade_date <= as_of, Valuation.pb.isnot(None))
            .order_by(Valuation.trade_date.desc())
            .limit(1)
        ).scalar_one_or_none()
        if p_val is not None:
            peer_pbs[p_code] = float(p_val)

    # 1. 同业PB分位（越低越好，平滑映射）
    peer_pb_pct = None
    if current_pb is not None and len(peer_pbs) >= 2 and stock_code in peer_pbs:
        peer_pb_pct = percentile_of(list(peer_pbs.values()), current_pb)

    # 2. PB-ROE估值安全边际：基于合理ROE回报率折现的理论PB与实际PB偏离度
    # 假设合理必要回报率 COE 为 10%，理论 PB = ROE / 0.10
    # 安全边际 = (理论PB - 实际PB) / 理论PB（折价越多安全边际越高，得分越高）
    pb_roe_margin = None
    if current_pb is not None and roe is not None and roe > 0:
        fair_pb = roe / 0.10
        pb_roe_margin = (fair_pb - current_pb) / fair_pb

    val_scores = {
        "PB_PERCENTILE_5Y": pb_percentile_score(pb_pct),
        "PB_INDUSTRY_PERCENTILE": pb_percentile_score(peer_pb_pct),
        "PB_ROE_MARGIN": higher_better_score(pb_roe_margin, bad=-0.40, good=0.40),
    }
    fund_scores = {
        "ROE": higher_better_score(roe, bad=0.03, good=0.15),
        "PROFIT_GROWTH": higher_better_score(profit_growth, bad=-0.05, good=0.15),
    }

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
    # 取数必须取 as_of 前最近 N 条（desc + limit 再反转为升序），否则升序+limit 会取到最旧数据
    def _closes(code: str) -> list[float]:
        rows = session.execute(
            select(DailyPrice.trade_date, DailyPrice.close_price)
            .where(DailyPrice.stock_code == code, DailyPrice.trade_date <= as_of)
            .order_by(DailyPrice.trade_date.desc())
            .limit(200)
        ).all()
        rows = list(reversed(rows))
        return [float(c) for _, c in rows if c is not None]

    def _momentum(prices: list[float], window: int) -> float | None:
        if len(prices) <= window or prices[-window] == 0:
            return None
        return prices[-1] / prices[-window] - 1

    def _amount_ratio(code: str) -> float | None:
        rows = session.execute(
            select(DailyPrice.amount)
            .where(DailyPrice.stock_code == code, DailyPrice.trade_date <= as_of)
            .order_by(DailyPrice.trade_date.desc())
            .limit(120)
        ).all()
        amounts = [float(a[0]) for a in list(reversed(rows)) if a[0] is not None]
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

    # 子指标明细：原始值/来源/规则/得分，供个股页展示与 indicator_results 落库
    # 权重从配置字典按 indicator_code 取，与评分计算同源（审查 #25）
    W = {
        **VALUATION_WEIGHTS, **DIVIDEND_WEIGHTS, **FUNDAMENTAL_WEIGHTS,
        **ASSET_QUALITY_WEIGHTS, **MARKET_CYCLE_WEIGHTS,
    }
    def _t(code, name, source, rule, raw, score):
        return (code, name, source, rule, raw, score, W.get(code, 0.0))

    trace = [
        _t("PB_PERCENTILE_5Y", "PB五年历史分位", "百度估值", "分位越低得分越高（平滑插值）", pb_pct, val_scores["PB_PERCENTILE_5Y"]),
        _t("PB_INDUSTRY_PERCENTILE", "同业可比PB分位", "同业最新估值", "可比组内PB越低得分越高", peer_pb_pct, val_scores["PB_INDUSTRY_PERCENTILE"]),
        _t("PB_ROE_MARGIN", "PB-ROE估值安全边际", "估值与ROE", "实际PB较理论PB折价越多得分越高", pb_roe_margin, val_scores["PB_ROE_MARGIN"]),
        _t("DIVIDEND_YIELD_TTM", "滚动股息率(TTM)", "分红明细+收盘价（自建）", "2%~6%线性，越高越好", current_dy, div_scores["DIVIDEND_YIELD_TTM"]),
        _t("DIVIDEND_YIELD_PERCENTILE_5Y", "股息率五年分位", "分红明细+收盘价（自建）", "分位越高得分越高", dy_pct, div_scores["DIVIDEND_YIELD_PERCENTILE_5Y"]),
        _t("DIVIDEND_CONTINUITY", "近5年分红稳定性", "分红明细（含中期）", "实施分红年份数/窗口年数", continuity, div_scores["DIVIDEND_CONTINUITY"]),
        _t("DIVIDEND_RISK_PREMIUM", "股息率-10年国债溢价", "分红明细+国债收益率", "-1%~3%线性，越高越好", premium, div_scores["DIVIDEND_RISK_PREMIUM"]),
        _t("ROE", "净资产收益率(加权)", "新浪财务指标", "3%~15%线性，越高越好", roe, fund_scores["ROE"]),
        _t("PROFIT_GROWTH", "归母净利润同比", "新浪财务指标", "-5%~15%线性，越高越好", profit_growth, fund_scores["PROFIT_GROWTH"]),
        _t("NPL_RATIO", "不良贷款率", "东财F10", "0.8%~2%线性，越低越好", npl, aq_scores["NPL_RATIO"]),
        _t("PROVISION_COVERAGE", "拨备覆盖率", "东财F10", "120%~400%线性，越高越好", prov, aq_scores["PROVISION_COVERAGE"]),
        _t("LOAN_PROVISION_RATIO", "贷款拨备率", "东财F10", "1.5%~5%线性，越高越好", lprov, aq_scores["LOAN_PROVISION_RATIO"]),
        _t("CAPITAL_ADEQUACY", "资本充足率", "东财F10", "10%~15%线性，越高越好", car, aq_scores["CAPITAL_ADEQUACY"]),
        _t("BANK_INDEX_TREND", "银行板块趋势(20日)", "东财指数行情", "-5%~10%线性，越高越好", idx_trend, mc_scores["BANK_INDEX_TREND"]),
        _t("RELATIVE_STRENGTH", "个股相对强弱(20日)", "东财指数/个股行情", "-5%~5%线性，越高越好", (stock_ret - idx_trend) if stock_ret is not None and idx_trend is not None else None, mc_scores["RELATIVE_STRENGTH"]),
        _t("RATE_ENVIRONMENT", "10年国债收益率变化", "东财国债收益率", "-0.2%~0.2%线性", rate_change, mc_scores["RATE_ENVIRONMENT"]),
        _t("MARKET_SENTIMENT", "成交情绪(量比20/60)", "东财指数行情", "-10%~20%线性，越高越好", sentiment, mc_scores["MARKET_SENTIMENT"]),
    ]

    completeness = compute_completeness(
        {"PB": current_pb, "DIVIDEND_YIELD": current_dy, "ROE": roe, "NPL_RATIO": npl}, stock_code
    )
    # 经营指标已入库，按真实 NPL/资本充足率执行风险检查
    risk_level, _ = check_risk(npl_ratio=npl, core_tier1_ratio=None, critical_missing=False)
    completeness_pct = 1.0 if npl is not None else 0.75

    # 建议引擎使用与评分一致的风险等级：DATA_INVALID → NO_RECOMMENDATION
    quality_score = (fund_score or 0.0) + (aq_score or 0.0)
    signal = generate_signal(
        stock_code, as_of, total, risk_level,
        quality_score=quality_score, valuation_score=val_score,
    )
    return {
        "dimension": dimension,
        "total": total,
        "status": status_from_score(total),
        "completeness": completeness_pct,
        "risk_level": risk_level,
        "signal": signal,
        "pb_percentile": pb_pct,
        "trace": trace,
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
            # 子指标明细落库：原始值/得分/权重，供个股页展开与追溯
            for item in result.get("trace", []):
                code_, _name_, _source_, _rule_, raw_, score_, weight_ = item
                session.add(
                    IndicatorResults(
                        stock_code=code,
                        indicator_code=code_,
                        observation_date=as_of,
                        raw_value=raw_,
                        score=round(score_, 2) if score_ is not None else None,
                        weight=weight_,
                        data_quality="VALID" if raw_ is not None else "MISSING",
                        model_version=version,
                    )
                )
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
