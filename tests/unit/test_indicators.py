"""Sprint 3 单元测试：指标计算（假仓库，不依赖数据库）。"""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from bank_thermometer.indicators.asset_quality import NPLTrendIndicator
from bank_thermometer.indicators.base import pct_change, percentile_of
from bank_thermometer.indicators.valuation import (
    PBIndustryPercentileIndicator,
    PBPercentileIndicator,
    PBROEMarginIndicator,
)


class FakeRepo:
    """固定数据仓库：valuation series 返回 PB 列表。"""

    def __init__(self, pb_values):
        self._values = pb_values

    def get_valuation_series(self, stock_code, end_date, years):
        return [{"pb": v} for v in self._values]


class TestPercentile:
    def test_basic(self):
        values = [0.5, 0.6, 0.7, 0.8, 0.9]
        assert percentile_of(values, 0.7) == 0.6  # 3/5

    def test_empty(self):
        assert percentile_of([], 0.5) is None

    def test_extremes(self):
        values = [0.5, 0.6]
        assert percentile_of(values, 0.1) == 0.0
        assert percentile_of(values, 0.9) == 1.0


class TestPctChange:
    def test_growth(self):
        assert pct_change(110.0, 100.0) == pytest.approx(0.1)

    def test_zero_previous(self):
        assert pct_change(110.0, 0) is None


class TestPBPercentileIndicator:
    def test_calculates_percentile(self):
        repo = FakeRepo([0.5, 0.6, 0.7, 0.8, 0.6])
        result = PBPercentileIndicator().calculate("600036", date(2026, 11, 27), repo)
        assert result["indicator_code"] == "PB_PERCENTILE_5Y"
        assert result["raw_value"] == pytest.approx(0.6)  # <=0.6 的比例 3/5
        assert result["sample_days"] == 5

    def test_missing_pb(self):
        repo = FakeRepo([None, None])
        result = PBPercentileIndicator().calculate("600036", date(2026, 11, 27), repo)
        assert result["raw_value"] is None
        assert result["data_quality"] == "INVALID"


class FakePeerRepo:
    def __init__(self, pbs, roe=None):
        self._pbs = pbs
        self._roe = roe

    def get_peer_latest_pbs(self, stock_code, as_of_date):
        return self._pbs

    def get_latest_pb(self, stock_code, as_of_date):
        return self._pbs.get(stock_code)

    def get_latest_roe(self, stock_code, as_of_date):
        return self._roe


class TestPBIndustryAndROEIndicators:
    def test_peer_percentile(self):
        repo = FakePeerRepo({"600036": 0.9, "601166": 0.5, "601998": 0.7})
        res = PBIndustryPercentileIndicator().calculate("601998", date(2026, 12, 1), repo)
        assert res["raw_value"] == pytest.approx(0.666667, rel=1e-4)

    def test_roe_margin(self):
        # roe=12% -> fair_pb = 1.2; actual pb=0.9 -> margin = (1.2 - 0.9) / 1.2 = 0.25
        repo = FakePeerRepo({"600036": 0.9}, roe=0.12)
        res = PBROEMarginIndicator().calculate("600036", date(2026, 12, 1), repo)
        assert res["raw_value"] == pytest.approx(0.25)


class TestNPLTrend:
    def test_rising_trend(self):
        class Repo:
            def get_npl_history(self, code, as_of, periods):
                return [1.0, 1.1, 1.2, 1.3]

        result = NPLTrendIndicator().calculate("600036", date(2026, 11, 27), Repo())
        assert result["raw_value"] == 1.0

    def test_stable_trend(self):
        class Repo:
            def get_npl_history(self, code, as_of, periods):
                return [1.2, 1.1, 1.2, 1.1]

        result = NPLTrendIndicator().calculate("600036", date(2026, 11, 27), Repo())
        assert result["raw_value"] == 0.0
