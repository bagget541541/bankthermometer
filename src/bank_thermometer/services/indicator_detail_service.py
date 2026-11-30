"""子指标明细服务：五维评分的全部子指标、原始值、来源、评分规则与扣分原因。

名称/来源/规则为静态映射（与 calculate_scores.trace 保持一致），原始值与得分读取 indicator_results。
"""

from datetime import date

from sqlalchemy import select

from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import IndicatorResults
from bank_thermometer.services.cache import cache_data
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)

# 维度 → [(code, 名称, 来源, 规则, 原始值格式化函数)]
DIMENSIONS = [
    ("估值吸引力 (25)", [
        ("PB_PERCENTILE_5Y", "PB五年历史分位", "百度估值", "分位越低得分越高，档位映射", "pct"),
    ]),
    ("股息吸引力 (20)", [
        ("DIVIDEND_YIELD_TTM", "最近12个月现金股息率(TTM)", "分红明细+收盘价（自建，含中期分红）", "2%以下0分，6%以上100分，线性", "pct"),
        ("DIVIDEND_YIELD_PERCENTILE_5Y", "股息率五年历史分位", "分红明细+收盘价（自建）", "分位越高得分越高", "pct"),
        ("DIVIDEND_CONTINUITY", "近5年分红稳定性", "分红明细（含中期分红）", "窗口内实施分红年份占比", "pct"),
        ("DIVIDEND_RISK_PREMIUM", "股息率相对10年国债溢价", "分红明细+国债收益率", "-1%以下0分，3%以上100分，线性", "pct"),
    ]),
    ("基本面质量 (25)", [
        ("ROE", "净资产收益率ROE（盈利质量）", "新浪财务指标", "3%以下0分，15%以上100分，线性", "pct"),
        ("PROFIT_GROWTH", "归母净利润同比（经营增长）", "新浪财务指标", "-5%以下0分，15%以上100分，线性", "pct"),
    ]),
    ("资产质量 (20)", [
        ("NPL_RATIO", "不良贷款率", "东财F10", "2%以上0分，0.8%以下100分，线性", "pct"),
        ("PROVISION_COVERAGE", "拨备覆盖率", "东财F10（拨备率×贷款/不良）", "120%以下0分，400%以上100分，线性", "ratio"),
        ("LOAN_PROVISION_RATIO", "贷款拨备率", "东财F10", "1.5%以下0分，5%以上100分，线性", "pct"),
        ("CAPITAL_ADEQUACY", "资本充足率", "东财F10", "10%以下0分，15%以上100分，线性", "pct"),
    ]),
    ("市场与周期 (10)", [
        ("BANK_INDEX_TREND", "银行板块20日趋势", "东财指数行情(399986)", "-5%以下0分，10%以上100分，线性", "pct"),
        ("RELATIVE_STRENGTH", "个股相对板块强弱(20日)", "东财个股/指数行情", "-5%以下0分，5%以上100分，线性", "pct"),
        ("RATE_ENVIRONMENT", "10年国债收益率近期变化", "东财国债收益率", "-0.2%~0.2%线性", "pct"),
        ("MARKET_SENTIMENT", "板块成交情绪(20/60日量比)", "东财指数行情", "-10%以下0分，20%以上100分，线性", "pct"),
    ]),
]


def _fmt(value, fmt: str) -> str:
    if value is None:
        return "—"
    v = float(value)
    if fmt == "pct":
        return f"{v:.2%}"
    if fmt == "ratio":
        return f"{v:.2f}x"
    return f"{v:.4f}"


def _deduct_reason(score, weight) -> str:
    """扣分原因：先把 0-100 制得分换算为权重分值再比较（审查 #16）。

    indicator_results.score 为 0~100 制，weight 为权重分值（如 5 分）；
    实际贡献 = score/100 × weight，必须用贡献值与满分比较，量纲才一致。
    """
    if score is None:
        return "数据缺失，该指标未计分（维度内重归一化）"
    w = float(weight)
    earned = float(score) / 100.0 * w
    if w <= 0:
        return ""
    if earned >= w * 0.8:
        return ""
    if earned >= w * 0.5:
        return f"扣 {w - earned:.1f} 分：指标表现中性偏弱"
    return f"扣 {w - earned:.1f} 分：指标表现偏弱，为维度主要失分点"


@cache_data
def get_indicator_detail(stock_code: str, as_of: date | None = None) -> dict:
    """返回 {维度名: [行dict...]}，每行含子指标/原始值/来源/规则/得分/满分/扣分原因。"""
    with connection.session_scope() as session:
        q = select(IndicatorResults).where(IndicatorResults.stock_code == stock_code)
        if as_of is not None:
            q = q.where(IndicatorResults.observation_date == as_of)
        rows = session.execute(
            q.order_by(IndicatorResults.observation_date.desc(), IndicatorResults.id.asc())
        ).scalars().all()
    if not rows:
        return {}
    latest_date = rows[0].observation_date
    by_code = {r.indicator_code: r for r in rows if r.observation_date == latest_date}

    out = {}
    for dim_name, items in DIMENSIONS:
        dim_rows = []
        for code, name, source, rule, fmt in items:
            r = by_code.get(code)
            raw = float(r.raw_value) if r and r.raw_value is not None else None
            score = float(r.score) if r and r.score is not None else None
            weight = float(r.weight) if r and r.weight is not None else 0.0
            dim_rows.append({
                "子指标": name,
                "代码": code,
                "原始值": _fmt(raw, fmt),
                "数据来源": source,
                "评分规则": rule,
                "得分": round(score, 1) if score is not None else "—",
                "满分": weight,
                "扣分原因": _deduct_reason(score, weight),
            })
        out[dim_name] = dim_rows
    out["_score_date"] = latest_date
    return out
