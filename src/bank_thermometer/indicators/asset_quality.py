"""资产质量指标（见工程设计 8.6）。

不能只按单期绝对值评分，还应观察变化趋势（如不良率连续上升触发风险关注）。
"""

from datetime import date

from bank_thermometer.domain.enums import DataQuality
from bank_thermometer.indicators.base import BaseIndicator


def _trend_rising(values: list[float], min_rise: float = 0.001) -> bool:
    """连续上升判断：最近各期均高于前一期（检查全部相邻期）。"""
    if len(values) < 2:
        return False
    recent = values[-4:]
    return all(recent[i] > recent[i - 1] + min_rise for i in range(1, len(recent)))


class _SinglePeriodIndicator(BaseIndicator):
    """单期读取的资产质量指标基类。"""

    field_name: str = ""

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        indicators = repository.get_indicators_as_of(stock_code, as_of_date)
        value = getattr(indicators, self.field_name, None) if indicators is not None else None
        quality = DataQuality.VALID if value is not None else DataQuality.INVALID
        return self.result(stock_code, as_of_date, value, quality)


class NPLRatioIndicator(_SinglePeriodIndicator):
    """不良贷款率 = 不良贷款余额 / 贷款总额。"""

    indicator_code = "NPL_RATIO"
    field_name = "npl_ratio"


class SpecialMentionRatioIndicator(_SinglePeriodIndicator):
    """关注类贷款比例。"""

    indicator_code = "SPECIAL_MENTION_RATIO"
    field_name = "special_mention_ratio"


class ProvisionCoverageIndicator(_SinglePeriodIndicator):
    """拨备覆盖率 = 贷款损失准备 / 不良贷款余额。"""

    indicator_code = "PROVISION_COVERAGE"
    field_name = "provision_coverage"


class LoanProvisionRatioIndicator(_SinglePeriodIndicator):
    """贷款拨备率 = 贷款损失准备 / 贷款总额。"""

    indicator_code = "LOAN_PROVISION_RATIO"
    field_name = "loan_provision_ratio"


class CapitalAdequacyIndicator(_SinglePeriodIndicator):
    """核心一级资本充足率（正式披露口径）。"""

    indicator_code = "CORE_TIER1_RATIO"
    field_name = "core_tier1_ratio"


class NPLTrendIndicator(BaseIndicator):
    """不良率趋势：连续恶化返回 1，用于风险引擎触发关注。"""

    indicator_code = "NPL_TREND"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        history = repository.get_npl_history(stock_code, as_of_date, periods=4)
        if not history:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        rising = _trend_rising([float(v) for v in history])
        return self.result(stock_code, as_of_date, 1.0 if rising else 0.0)
