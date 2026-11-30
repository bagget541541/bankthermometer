"""核心领域对象：统一日期、金额（元）与比例（小数）口径。"""

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Bank:
    stock_code: str          # 六位字符串
    stock_name: str
    bank_type: str
    listing_date: date | None = None
    is_active: bool = True


@dataclass
class FinancialReport:
    stock_code: str
    report_period: date
    announcement_date: date
    data_available_date: date
    revenue: float | None = None
    net_profit: float | None = None
    net_profit_parent: float | None = None
    roe: float | None = None
    eps: float | None = None
    bvps: float | None = None
    data_version: int = 1


@dataclass
class BankIndicator:
    stock_code: str
    report_period: date
    announcement_date: date
    data_available_date: date
    nim: float | None = None
    npl_ratio: float | None = None
    special_mention_ratio: float | None = None
    provision_coverage: float | None = None
    loan_provision_ratio: float | None = None
    capital_adequacy_ratio: float | None = None
    core_tier1_ratio: float | None = None


@dataclass
class IndicatorResult:
    stock_code: str
    indicator_code: str
    observation_date: date
    raw_value: float | None
    normalized_value: float | None
    score: float | None
    weight: float
    data_quality: str
    model_version: str
    reasons: list[str] = field(default_factory=list)


@dataclass
class InvestmentSignal:
    stock_code: str
    signal_date: date
    total_score: float
    risk_level: str
    investment_status: str
    recommended_action: str
    position_min: float | None
    position_max: float | None
    reasons: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    invalidation_conditions: list[str] = field(default_factory=list)
    model_version: str = ""
