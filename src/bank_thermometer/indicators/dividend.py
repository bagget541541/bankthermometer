"""股息指标：滚动股息率、历史分位、分红连续性、股息风险溢价（见工程设计 8.4）。"""

from datetime import date

from bank_thermometer.domain.enums import DataQuality
from bank_thermometer.indicators.base import BaseIndicator, percentile_of


class DividendYieldIndicator(BaseIndicator):
    """滚动股息率：过去12个月实际现金分红 / 当前股价。

    只计已实施分红（dividend_status == IMPLEMENTED），未实施预案不得计入。
    """

    indicator_code = "DIVIDEND_YIELD_TTM"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        data = repository.get_dividend_ttm(stock_code, as_of_date)
        if data is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INVALID)
        dps_sum, price = data  # (近12个月每股现金分红合计, 当前股价)
        if not price or price <= 0:
            return self.result(stock_code, as_of_date, None, DataQuality.INVALID)
        value = (dps_sum or 0.0) / price
        return self.result(stock_code, as_of_date, value)


class DividendYieldPercentileIndicator(BaseIndicator):
    """股息率五年历史分位：越高越有吸引力。"""

    indicator_code = "DIVIDEND_YIELD_PERCENTILE_5Y"
    years = 5

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        series = repository.get_valuation_series(stock_code, as_of_date, years=self.years)
        values = [float(r["dividend_yield"]) for r in series if r.get("dividend_yield") is not None]
        current = values[-1] if values else None
        if current is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INVALID)
        return self.result(stock_code, as_of_date, percentile_of(values, current))


class DividendContinuityIndicator(BaseIndicator):
    """分红连续性：过去五年实际实施现金分红的年份占比。"""

    indicator_code = "DIVIDEND_CONTINUITY"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        implemented_years = repository.get_implemented_dividend_years(stock_code, as_of_date, years=5)
        if implemented_years is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INVALID)
        return self.result(stock_code, as_of_date, implemented_years / 5.0)


class DividendRiskPremiumIndicator(BaseIndicator):
    """股息风险溢价：股息率 - 同日期10年期国债收益率（口径需一致）。"""

    indicator_code = "DIVIDEND_RISK_PREMIUM"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        dy = DividendYieldIndicator().calculate(stock_code, as_of_date, repository)
        bond = repository.get_macro_value("CN10Y_YIELD", as_of_date)
        if dy["raw_value"] is None or bond is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        return self.result(stock_code, as_of_date, dy["raw_value"] - float(bond))
