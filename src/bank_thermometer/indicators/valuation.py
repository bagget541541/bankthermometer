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


class PBIndustryPercentileIndicator(BaseIndicator):
    """同业可比PB分位：同类型可比银行组中PB所处分位数（越低越有吸引力）。"""

    indicator_code = "PB_INDUSTRY_PERCENTILE"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        # peer_pbs 为同类银行在 as_of_date 的当前有效 PB 字典 {code: pb}
        peer_pbs = repository.get_peer_latest_pbs(stock_code, as_of_date)
        current = peer_pbs.get(stock_code)
        if current is None or len(peer_pbs) < 2:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        values = list(peer_pbs.values())
        pct = percentile_of(values, current)
        result = self.result(stock_code, as_of_date, pct)
        result["peer_count"] = len(values)
        return result


class PBROEMarginIndicator(BaseIndicator):
    """PB-ROE估值安全边际：ROE支撑下的理论PB与实际PB偏离度。

    理论PB简版模型：理论PB = ROE / 0.10（假设必要回报率 COE=10%）。
    估值安全边际 = (理论PB - 实际PB) / 理论PB。
    安全边际越高（实际PB相对于ROE折价越多），吸引力越强。
    """

    indicator_code = "PB_ROE_MARGIN"

    def calculate(self, stock_code: str, as_of_date: date, repository) -> dict:
        pb = repository.get_latest_pb(stock_code, as_of_date)
        roe = repository.get_latest_roe(stock_code, as_of_date)
        if pb is None or roe is None or roe <= 0:
            return self.result(stock_code, as_of_date, None, DataQuality.INCOMPLETE)
        # 年化或最新ROE基准，假设长期合理要求回报率为 10%
        fair_pb = roe / 0.10
        margin = (fair_pb - pb) / fair_pb
        return self.result(stock_code, as_of_date, margin)
