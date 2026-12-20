"""投资建议引擎：评分 → 状态 → 建议，风险否决优先（见工程设计 11）。"""

from datetime import date

from bank_thermometer.config.loader import load_decision_rules
from bank_thermometer.domain.enums import RiskLevel
from bank_thermometer.scoring.scorer import status_from_score


def action_for_score(score: float | None) -> tuple[str, str]:
    """综合评分 → (建议动作, 投资状态)。score_action 配置驱动。"""
    if score is None:
        return "NO_RECOMMENDATION", "NO_RECOMMENDATION"
    status = status_from_score(score)
    for rule in load_decision_rules()["score_actions"]:
        if score >= rule["min_score"]:
            return rule["action"], status
    return "WATCH", status


def apply_risk_override(action: str, risk_level: RiskLevel) -> tuple[str, list[str]]:
    """风险否决：DATA_INVALID 不输出建议，HIGH 退出评估，WATCH 降低积极程度。"""
    overrides = load_decision_rules()["risk_overrides"]
    reasons = []
    if risk_level.value in overrides:
        override_action = overrides[risk_level.value]
        if override_action != action:
            reasons.append(f"风险等级 {risk_level.value} 触发否决：{action} → {override_action}")
        return override_action, reasons
    return action, reasons


def position_range(action: str, risk_level: RiskLevel) -> tuple[float | None, float | None]:
    """建议仓位区间；风险触发时仓位上限自动降低。"""
    cfg = load_decision_rules()
    range_pair = cfg["position_by_status"].get(action)
    if range_pair is None:
        return None, None
    lo, hi = range_pair
    if risk_level == RiskLevel.WATCH:
        cap = cfg["position_constraints"]["high_risk_position_cap"]
        hi = min(hi, cap)
    return lo, hi


def generate_signal(
    stock_code: str,
    signal_date: date,
    total_score: float | None,
    risk_level: RiskLevel,
    quality_score: float | None = None,
    valuation_score: float | None = None,
) -> dict:
    """生成完整投资建议：必须包含原因，不允许只返回动作标签。

    阶段三规则联动（规则C增强）：
    若基本面+资产质量得分优异（quality_score >= 38分，即53分的70%以上），
    即使仅因估值项得分偏低使得总分落在 WATCH(45~60)，也不判为弱势观察，
    而是升级为 HOLD（持有观察/逢调整关注），避免对优质行盲目建议减仓或离场。
    """
    action, status = action_for_score(total_score)
    reasons: list[str] = []
    risks: list[str] = []

    # 规则C增强：基本面及资产质量极优时的估值容忍机制
    if action == "WATCH" and quality_score is not None and quality_score >= 38.0:
        action = "HOLD"
        reasons.append(f"资产质量与基本面优异(质量分{quality_score:.1f}>=38)，对估值保持容忍，动作由WATCH调优为HOLD")

    action, override_reasons = apply_risk_override(action, risk_level)
    reasons.extend(override_reasons)

    if action == "NO_RECOMMENDATION":
        risks.append("数据不完整或异常，无法形成可靠结论")
    elif risk_level == RiskLevel.HIGH:
        risks.append("存在重大风险信号，暂停积极建仓")

    if total_score is not None:
        reasons.append(f"综合评分 {total_score} 对应状态 {status}")
    pos_min, pos_max = position_range(action, risk_level)

    return {
        "stock_code": stock_code,
        "signal_date": signal_date,
        "total_score": total_score,
        "risk_level": risk_level.value,
        "investment_status": status,
        "recommended_action": action,
        "position_min": pos_min,
        "position_max": pos_max,
        "reasons": reasons or ["按综合评分映射生成"],
        "risks": risks,
        "invalidation_conditions": [
            "资产质量持续恶化",
            "盈利能力明显下降",
            "核心风险指标缺失导致数据异常",
        ],
    }
