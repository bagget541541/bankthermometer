"""指标计算基类：所有指标支持 as_of_date，防止误用未来数据。"""

from datetime import date
from typing import Any, Protocol

from bank_thermometer.domain.enums import DataQuality
from bank_thermometer.domain.exceptions import InsufficientDataError


class Repository(Protocol):
    """指标计算所需的数据访问接口，由 repositories 层实现。"""

    def get_valuation_series(self, stock_code: str, end_date: date, years: int) -> Any: ...

    def get_financial_as_of(self, stock_code: str, as_of_date: date) -> Any: ...

    def get_indicators_as_of(self, stock_code: str, as_of_date: date) -> Any: ...


class BaseIndicator:
    """所有指标统一输入输出结构（见工程设计 8.2）。"""

    indicator_code: str = ""

    def calculate(self, stock_code: str, as_of_date: date, repository: Repository) -> dict:
        raise NotImplementedError

    def result(
        self,
        stock_code: str,
        observation_date: date,
        raw_value: float | None,
        data_quality: DataQuality | None = None,
    ) -> dict:
        if raw_value is None and data_quality is None:
            # 仅当调用方未显式指定质量档位时才回退 INVALID；
            # 调用方传 INCOMPLETE（样本尚缺）不应被改写（审查 #7）
            data_quality = DataQuality.INVALID
        elif data_quality is None:
            data_quality = DataQuality.VALID
        return {
            "stock_code": stock_code,
            "indicator_code": self.indicator_code,
            "observation_date": observation_date,
            "raw_value": raw_value,
            "data_quality": data_quality.value,
        }


def percentile_of(series: list[float], current: float) -> float | None:
    """历史分位：historical <= current 的比例。

    任何一天的有效样本都不包含 as_of_date 之后的数据（调用方保证）。
    """
    valid = [v for v in series if v is not None]
    if not valid:
        return None
    return sum(1 for v in valid if v <= current) / len(valid)


def pct_change(current: float | None, previous: float | None) -> float | None:
    """同比增长率：本期/上年同期 - 1。"""
    if current is None or previous is None or previous == 0:
        return None
    return current / previous - 1


def ensure_sample_enough(samples: int, minimum: int = 30, hint: str = "") -> None:
    if samples < minimum:
        raise InsufficientDataError(f"历史样本不足({samples}<{minimum}) {hint}")
