"""风险引擎：独立于评分引擎，风险判断不依赖总分（见工程设计 10）。

风险等级：NORMAL / WATCH / HIGH / DATA_INVALID。风险否决优先级高于综合评分。
"""

from bank_thermometer.domain.enums import RiskLevel

# 阈值需按监管要求与同业分布校准，以下为第一版初始参数
NPL_WATCH = 0.02          # 不良率关注阈值
NPL_HIGH = 0.04           # 不良率高风险阈值
CORE_TIER1_LOW = 0.085    # 核心一级资本充足率监管红线附近


def check_risk(
    npl_ratio: float | None,
    npl_trend_rising: bool = False,
    core_tier1_ratio: float | None = None,
    critical_missing: bool = False,
) -> tuple[RiskLevel, list[str]]:
    """返回 (最高风险等级, 触发规则编号列表)。"""
    triggered: list[str] = []
    level = RiskLevel.NORMAL

    if critical_missing:
        triggered.append("R003:data_missing")
        level = RiskLevel.DATA_INVALID

    if npl_ratio is not None:
        if npl_ratio >= NPL_HIGH:
            triggered.append("R002:npl_high")
            level = max(level, RiskLevel.HIGH, key=lambda x: list(RiskLevel).index(x))
        elif npl_ratio >= NPL_WATCH or npl_trend_rising:
            triggered.append("R001:npl_deterioration")
            level = max(level, RiskLevel.WATCH, key=lambda x: list(RiskLevel).index(x))

    if core_tier1_ratio is not None and core_tier1_ratio < CORE_TIER1_LOW:
        triggered.append("R002:capital_pressure")
        level = max(level, RiskLevel.HIGH, key=lambda x: list(RiskLevel).index(x))

    return level, triggered
