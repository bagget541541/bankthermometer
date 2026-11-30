"""估值指标：PB、PB/PE 历史分位（见工程设计 8.3）。"""

from datetime import date

from bank_thermometer.domain.enums import DataQuality
from bank_thermometer.indicators.base import BaseIndicator, percentile_of


class PBIndicator(BaseIndicator):
    indicator_code = "PB"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        # get_valuation_series 统一返回行字典列表（与兄弟指标同口径，审查 #18）
        rows = repository.get_valuation_series(stock_code, as_of_date, years=0)
        pb = float(rows[-1]["pb"]) if rows and rows[-1].get("pb") is not None else None
        return self.result(stock_code, as_of_date, pb)


class PBPercentileIndicator(BaseIndicator):
    """PB五年历史分位：越低越有吸引力。上市不足五年的银行用可用历史并标记样本。"""

    indicator_code = "PB_PERCENTILE_5Y"
    years = 5

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        series = repository.get_valuation_series(stock_code, as_of_date, years=self.years)
        values = [float(r["pb"]) for r in series if r.get("pb") is not None]
        current = values[-1] if values else None
        if current is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INVALID)
        pct = percentile_of(values, current)
        result = self.result(stock_code, as_of_date, pct)
        result["sample_days"] = len(values)
        return result


class PEPercentileIndicator(BaseIndicator):
    """PE历史分位：辅助指标（银行PE受非经常性损益影响大）。"""

    indicator_code = "PE_PERCENTILE_5Y"
    years = 5

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        series = repository.get_valuation_series(stock_code, as_of_date, years=self.years)
        values = [float(r["pe"]) for r in series if r.get("pe") is not None]
        current = values[-1] if values else None
        if current is None:
            return self.result(stock_code, as_of_date, None, DataQuality.INVALID)
        return self.result(stock_code, as_of_date, percentile_of(values, current))
