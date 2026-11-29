"""数据完整度计算与质量报告（见工程设计 7.3）。

完整度 = 有效指标数量 / 应有指标数量。
低于门槛时限制评分与建议输出。
"""

from dataclasses import dataclass, field

import pandas as pd

from bank_thermometer.config.loader import load_indicators

# 完整度门槛（初始工程参数，随测试调整）
NORMAL_THRESHOLD = 0.90
WARNING_THRESHOLD = 0.80


@dataclass
class QualityReport:
    stock_code: str
    total_indicators: int
    valid_indicators: int
    missing_critical: list[str] = field(default_factory=list)

    @property
    def completeness(self) -> float:
        if self.total_indicators == 0:
            return 0.0
        return self.valid_indicators / self.total_indicators

    @property
    def status(self) -> str:
        """NORMAL / WARNING / BLOCKED"""
        c = self.completeness
        if self.missing_critical:
            return "BLOCKED"
        if c >= NORMAL_THRESHOLD:
            return "NORMAL"
        if c >= WARNING_THRESHOLD:
            return "WARNING"
        return "BLOCKED"


def compute_completeness(
    values: dict[str, float | None], stock_code: str = ""
) -> QualityReport:
    """values: indicator_code → 当前值（None 表示缺失）。"""
    critical = (
        load_indicators().get("missing_policy", {}).get("critical_indicators", [])
    )
    valid = sum(1 for v in values.values() if v is not None and not pd.isna(v))
    missing_critical = [
        code for code in critical if values.get(code) is None or pd.isna(values[code])
    ]
    return QualityReport(
        stock_code=stock_code,
        total_indicators=len(values),
        valid_indicators=valid,
        missing_critical=missing_critical,
    )
