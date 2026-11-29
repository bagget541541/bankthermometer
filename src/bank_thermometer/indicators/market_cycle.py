"""市场与周期指标：板块趋势、相对强弱、利率环境（见工程设计 8.3 市场部分）。"""

from datetime import date

from bank_thermometer.domain.enums import DataQuality
from bank_thermometer.indicators.base import BaseIndicator


def _ma_return(prices: list[float], window: int) -> float | None:
    """window 日收益率（收盘价相对 window 日前）。"""
    if len(prices) <= window or prices[-window] == 0:
        return None
    return prices[-1] / prices[-window] - 1


class BankIndexTrendIndicator(BaseIndicator):
    """银行板块趋势：指数 20/60 日收益率。"""

    indicator_code = "BANK_INDEX_TREND"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        prices = repository.get_index_prices("BANK_INDEX", as_of_date, days=61)
        if not prices:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        value = _ma_return([float(p) for p in prices], 20)
        return self.result(stock_code, as_of_date, value)


class RelativeStrengthIndicator(BaseIndicator):
    """个股相对银行指数强弱：个股20日收益 - 指数20日收益。"""

    indicator_code = "RELATIVE_STRENGTH"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        stock_prices = repository.get_stock_prices(stock_code, as_of_date, days=61)
        index_prices = repository.get_index_prices("BANK_INDEX", as_of_date, days=61)
        if not stock_prices or not index_prices:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        stock_ret = _ma_return([float(p) for p in stock_prices], 20)
        index_ret = _ma_return([float(p) for p in index_prices], 20)
        if stock_ret is None or index_ret is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        return self.result(stock_code, as_of_date, stock_ret - index_ret)


class RateEnvironmentIndicator(BaseIndicator):
    """利率环境：10年期国债收益率近期变化（下行对银行息差偏空，此处记录原始变化）。"""

    indicator_code = "RATE_ENVIRONMENT"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        current = repository.get_macro_value("CN10Y_YIELD", as_of_date)
        previous = repository.get_macro_value("CN10Y_YIELD", as_of_date, days_back=60)
        if current is None or previous is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        return self.result(stock_code, as_of_date, float(current) - float(previous))
