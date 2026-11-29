"""基本面指标：ROE、NIM、营收/净利润同比增长（见工程设计 8.5）。

使用连续多期数据，仅凭单期数据不评分。
"""

from datetime import date

from bank_thermometer.domain.enums import DataQuality
from bank_thermometer.indicators.base import BaseIndicator, pct_change


class ROEIndicator(BaseIndicator):
    """加权平均净资产收益率，优先采用银行正式披露口径。"""

    indicator_code = "ROE"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        report = repository.get_financial_as_of(stock_code, as_of_date)
        roe = getattr(report, "roe", None) if report is not None else None
        quality = DataQuality.VALID if roe is not None else DataQuality.INVALID
        return self.result(stock_code, as_of_date, roe, quality)


class NIMIndicator(BaseIndicator):
    """净息差：优先采用银行正式披露值，不得用利息净收入/贷款余额替代。"""

    indicator_code = "NIM"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        indicators = repository.get_indicators_as_of(stock_code, as_of_date)
        nim = getattr(indicators, "nim", None) if indicators is not None else None
        quality = DataQuality.VALID if nim is not None else DataQuality.INVALID
        return self.result(stock_code, as_of_date, nim, quality)


class RevenueGrowthIndicator(BaseIndicator):
    """营收同比增长率：本期/上年同期 - 1。季度与年度分开处理。"""

    indicator_code = "REVENUE_GROWTH"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        current, previous = repository.get_financial_yoy(stock_code, as_of_date, field="revenue")
        value = pct_change(current, previous)
        quality = DataQuality.VALID if value is not None else DataQuality.INVALID
        return self.result(stock_code, as_of_date, value, quality)


class ProfitGrowthIndicator(BaseIndicator):
    """归母净利润同比增长率。"""

    indicator_code = "PROFIT_GROWTH"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        current, previous = repository.get_financial_yoy(
            stock_code, as_of_date, field="net_profit_parent"
        )
        value = pct_change(current, previous)
        quality = DataQuality.VALID if value is not None else DataQuality.INVALID
        return self.result(stock_code, as_of_date, value, quality)
