"""风险引擎：独立于评分引擎，风险判断不依赖总分（见工程设计 10）。

风险等级：NORMAL / WATCH / HIGH / DATA_INVALID。风险否决优先级高于综合评分。
"""

from bank_thermometer.config.loader import load_scoring
from bank_thermometer.domain.enums import RiskLevel

# 阈值从 configs/scoring.yaml 的 risk 节读取（补审 #37：原硬编码）；以下常量仅作配置缺失时的回退
NPL_WATCH = 0.02          # 不良率关注阈值
NPL_HIGH = 0.04           # 不良率高风险阈值
CORE_TIER1_LOW = 0.085    # 核心一级资本充足率监管红线附近


def _risk_thresholds() -> dict:
    return load_scoring().get("risk") or {}


# 风险等级严重度显式映射，不依赖枚举声明顺序（审查 #20）
_SEVERITY = {
    RiskLevel.NORMAL: 0,
    RiskLevel.WATCH: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.DATA_INVALID: 3,
}


def _severer(a: RiskLevel, b: RiskLevel) -> RiskLevel:
    return a if _SEVERITY[a] >= _SEVERITY[b] else b


def check_risk(
    npl_ratio: float | None,
    npl_trend_rising: bool = False,
    core_tier1_ratio: float | None = None,
    critical_missing: bool = False,
) -> tuple[RiskLevel, list[str]]:
    """返回 (最高风险等级, 触发规则编号列表)。"""
    triggered: list[str] = []
    level = RiskLevel.NORMAL
    thresholds = _risk_thresholds()
    npl_watch = float(thresholds.get("npl_watch", NPL_WATCH))
    npl_high = float(thresholds.get("npl_high", NPL_HIGH))
    core_tier1_low = float(thresholds.get("core_tier1_low", CORE_TIER1_LOW))

    if critical_missing:
        triggered.append("R003:data_missing")
        level = RiskLevel.DATA_INVALID

    if npl_ratio is not None:
        if npl_ratio >= npl_high:
            triggered.append("R002:npl_high")
            level = _severer(level, RiskLevel.HIGH)
        elif npl_ratio >= npl_watch or npl_trend_rising:
            triggered.append("R001:npl_deterioration")
            level = _severer(level, RiskLevel.WATCH)

    if core_tier1_ratio is not None and core_tier1_ratio < core_tier1_low:
        triggered.append("R002:capital_pressure")
        level = _severer(level, RiskLevel.HIGH)

    return level, triggered
