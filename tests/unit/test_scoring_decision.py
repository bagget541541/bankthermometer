"""Sprint 4 单元测试：评分、风险否决、建议映射（对应工程设计 18.4 关键验收测试）。"""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from bank_thermometer.decision.signal_engine import (
    action_for_score,
    apply_risk_override,
    generate_signal,
    position_range,
)
from bank_thermometer.domain.enums import RiskLevel
from bank_thermometer.scoring.normalizer import higher_better_score, pb_percentile_score
from bank_thermometer.scoring.risk_engine import check_risk
from bank_thermometer.scoring.scorer import dimension_score, status_from_score, total_score


class TestNormalizer:
    def test_pb_percentile_score_low_is_high(self):
        # 0.05 分位在 [0.0, 100] 与 [0.10, 90] 之间插值 -> 95.0
        assert pb_percentile_score(0.05) == pytest.approx(95.0)
        # 0.85 分位在 [0.75, 50] 与 [0.90, 30] 之间插值 -> 36.6667
        assert pb_percentile_score(0.85) == pytest.approx(36.666667, rel=1e-4)
        assert pb_percentile_score(0.0) == 100.0
        assert pb_percentile_score(1.0) == 15.0
        assert pb_percentile_score(None) is None

    def test_higher_better(self):
        assert higher_better_score(0.12, bad=0.05, good=0.15) == pytest.approx(70.0)
        assert higher_better_score(None, 0, 1) is None


class TestScorer:
    def test_dimension_score_renormalize_on_missing(self):
        # 缺失指标重归一化：两个指标各占50权重，缺失一个时另一个占满
        score, valid_ratio = dimension_score({"A": 100.0, "B": None}, {"A": 5.0, "B": 5.0})
        assert score == pytest.approx(10.0)  # 满分10
        assert valid_ratio == pytest.approx(0.5)

    def test_total_score(self):
        assert total_score({"a": 10, "b": 20, "c": None, "d": 5, "e": 2}) == 37.0
        assert total_score({"a": None}) is None

    def test_status_mapping(self):
        assert status_from_score(90) == "HIGH_ATTRACTIVE"
        assert status_from_score(80) == "ATTRACTIVE"
        assert status_from_score(65) == "NEUTRAL"
        assert status_from_score(50) == "WEAK"
        assert status_from_score(10) == "LOW_ATTRACTIVE"
        assert status_from_score(None) == "NO_RECOMMENDATION"

    def test_reproducible(self):
        # 验收测试一：同数据同版本重复计算结果一致
        s1 = total_score({"valuation": 20, "dividend": 15, "fundamental": 18, "asset_quality": 16, "market_cycle": 5})
        s2 = total_score({"valuation": 20, "dividend": 15, "fundamental": 18, "asset_quality": 16, "market_cycle": 5})
        assert s1 == s2 == 74.0


class TestRiskEngine:
    def test_normal(self):
        level, rules = check_risk(npl_ratio=0.012, core_tier1_ratio=0.10)
        assert level == RiskLevel.NORMAL

    def test_watch_on_npl(self):
        level, rules = check_risk(npl_ratio=0.025, core_tier1_ratio=0.10)
        assert level == RiskLevel.WATCH

    def test_high_on_capital(self):
        level, _ = check_risk(npl_ratio=0.012, core_tier1_ratio=0.08)
        assert level == RiskLevel.HIGH

    def test_data_invalid_on_critical_missing(self):
        level, _ = check_risk(npl_ratio=None, critical_missing=True)
        assert level == RiskLevel.DATA_INVALID


class TestDecisionEngine:
    def test_score_to_action(self):
        assert action_for_score(88)[0] == "ADD_POSITION"
        assert action_for_score(78)[0] == "INITIAL_BUILD"
        assert action_for_score(65)[0] == "HOLD"

    def test_risk_override_beats_score(self):
        # 验收测试四：风险等级 HIGH 覆盖普通评分建议
        action, _ = apply_risk_override("INITIAL_BUILD", RiskLevel.HIGH)
        assert action == "EXIT_REVIEW"
        action, _ = apply_risk_override("ADD_POSITION", RiskLevel.DATA_INVALID)
        assert action == "NO_RECOMMENDATION"

    def test_signal_has_reasons(self):
        signal = generate_signal("600036", date(2026, 11, 29), 82.5, RiskLevel.NORMAL)
        assert signal["recommended_action"] == "INITIAL_BUILD"
        assert signal["reasons"]
        assert signal["invalidation_conditions"]

    def test_no_positive_advice_on_data_invalid(self):
        # 验收测试三：核心风险指标缺失时不输出积极建议
        signal = generate_signal("600036", date(2026, 11, 29), 90.0, RiskLevel.DATA_INVALID)
        assert signal["recommended_action"] == "NO_RECOMMENDATION"

    def test_watch_risk_caps_position(self):
        lo, hi = position_range("INITIAL_BUILD", RiskLevel.WATCH)
        assert hi <= 0.10
        lo2, hi2 = position_range("INITIAL_BUILD", RiskLevel.NORMAL)
        assert hi2 > hi
