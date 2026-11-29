"""评分引擎：维度评分、综合评分、数据完整度约束（见工程设计 9.3-9.6）。"""

from datetime import date

from bank_thermometer.config.loader import load_scoring, model_version
from bank_thermometer.domain.enums import RiskLevel
from bank_thermometer.processors.quality_checker import QualityReport


def dimension_score(indicator_scores: dict[str, float | None],
                    weights: dict[str, float]) -> tuple[float | None, float]:
    """维度得分 = Σ(指标得分/100 × 权重) × (总权重/有效权重)。

    指标得分 0～100；权重为该维度内的分值（满分 = 权重之和）。
    缺失指标在同一维度内重归一化（非关键），返回 (维度得分, 有效权重占比)。
    """
    total_weight = sum(weights.values())
    if total_weight == 0:
        return None, 0.0
    valid_weight = 0.0
    acc = 0.0
    for code, score in indicator_scores.items():
        w = weights.get(code, 0.0)
        if score is None:
            continue
        acc += (score / 100.0) * w
        valid_weight += w
    if valid_weight == 0:
        return None, 0.0
    return acc * (total_weight / valid_weight), valid_weight / total_weight


def total_score(dimension_scores: dict[str, float | None]) -> float | None:
    """综合得分 = 五维得分之和（每维满分见 total_weights）。缺失维度置 None 项跳过。"""
    values = [v for v in dimension_scores.values() if v is not None]
    if not values:
        return None
    return round(sum(values), 2)


def status_from_score(score: float | None) -> str:
    """综合得分 → 投资状态（阈值待回测验证）。"""
    if score is None:
        return "NO_RECOMMENDATION"
    t = load_scoring()["thresholds"]
    if score >= t["excellent"]:
        return "HIGH_ATTRACTIVE"
    if score >= t["attractive"]:
        return "ATTRACTIVE"
    if score >= t["neutral"]:
        return "NEUTRAL"
    if score >= t["weak"]:
        return "WEAK"
    return "LOW_ATTRACTIVE"


def data_completeness_factor(report: QualityReport) -> float:
    """数据完整度低于门槛时限制输出（0.9 正常 / 0.8-0.9 标记 / <0.8 禁止常规建议）。"""
    return report.completeness


def score_snapshot(stock_code: str, score_date: date,
                   dimension_scores: dict[str, float | None],
                   completeness: float, risk_level: RiskLevel) -> dict:
    """评分快照：保存评分过程各环节，保证可追溯、可复现。"""
    return {
        "stock_code": stock_code,
        "score_date": score_date,
        **{f"{k}_score": (round(v, 2) if v is not None else None) for k, v in dimension_scores.items()},
        "total_score": total_score(dimension_scores),
        "investment_status": status_from_score(total_score(dimension_scores)),
        "data_completeness": round(completeness, 4),
        "risk_level": risk_level.value,
        "model_version": model_version(),
    }
