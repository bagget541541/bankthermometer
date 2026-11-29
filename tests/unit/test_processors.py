"""Sprint 2 单元测试：标准化、校验、完整度、重试。"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from bank_thermometer.collectors.retry import with_retry
from bank_thermometer.processors.normalizer import normalize_stock_code, percent_to_decimal
from bank_thermometer.processors.quality_checker import compute_completeness
from bank_thermometer.processors.validator import validate_daily_price, validate_dividend


class TestNormalizer:
    def test_stock_code(self):
        assert normalize_stock_code("600036") == "600036"
        assert normalize_stock_code("000001.SZ") == "000001"
        assert normalize_stock_code("1") == "000001"

    def test_percent_to_decimal(self):
        assert percent_to_decimal(1.65) == pytest.approx(0.0165)
        assert percent_to_decimal(0.0165, is_percent=False) == pytest.approx(0.0165)
        assert percent_to_decimal(None) is None

    def test_percent_to_decimal_explicit_no_guess(self):
        # 审查 #3：低比例与负数不得按数值大小猜测口径
        assert percent_to_decimal(0.38) == pytest.approx(0.0038)
        assert percent_to_decimal(-3.5) == pytest.approx(-0.035)
        assert percent_to_decimal(0) == 0.0


class TestValidator:
    def test_daily_price_rejects_nonpositive_close(self):
        df = pd.DataFrame(
            {"close": [10.0, 0.0, 12.0], "high": [11, 1, 13], "low": [9, 0.5, 11], "volume": [100, 100, 100]}
        )
        out, issues = validate_daily_price(df)
        assert len(out) == 2
        assert issues

    def test_dividend_ex_date_logic(self):
        df = pd.DataFrame(
            {"dividend_per_share": [0.5, -0.1], "record_date": ["2026-06-01", "2026-06-01"],
             "ex_dividend_date": ["2026-06-02", "2026-05-01"]}
        )
        _, issues = validate_dividend(df)
        assert len(issues) == 2


class TestQualityChecker:
    def test_completeness_and_critical(self):
        report = compute_completeness(
            {"ROE": 0.11, "NPL_RATIO": None, "PROVISION_COVERAGE": 200.0, "PB_PERCENTILE_5Y": 0.3},
            stock_code="600036",
        )
        assert report.completeness == pytest.approx(0.75)
        assert "NPL_RATIO" in report.missing_critical
        assert report.status == "BLOCKED"


class TestRetry:
    def test_retry_then_success(self):
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] < 3:
                raise RuntimeError("fail")
            return "ok"

        assert with_retry(flaky, "test", backoff_seconds=(0, 0, 0)) == "ok"
        assert calls["n"] == 3
