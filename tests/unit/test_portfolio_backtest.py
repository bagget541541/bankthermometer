"""单元测试：组合策略回测（Sprint 6.5/6.6）。"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from bank_thermometer.backtest.portfolio import (
    PortfolioConfig,
    parameter_sensitivity,
    run_portfolio_backtest,
)


def _panel(days: int = 400, start_value: float = 100.0, step: float = 0.1):
    start = date(2025, 1, 1)
    return {
        start + timedelta(days=i): start_value + step * i for i in range(days)
    }


def _scores(threshold_code: str = "A"):
    # 3 个月末信号日：2025-01-31 / 2025-02-28 / 2025-03-31
    return {
        date(2025, 1, 31): [(threshold_code, 80.0, "NORMAL"), ("B", 50.0, "NORMAL")],
        date(2025, 2, 28): [(threshold_code, 80.0, "NORMAL"), ("B", 50.0, "NORMAL")],
        date(2025, 3, 31): [(threshold_code, 80.0, "NORMAL"), ("B", 50.0, "NORMAL")],
    }


class TestPortfolioBacktest:
    def test_basic_positive_return(self):
        prices = {"A": _panel(), "B": _panel()}
        index = _panel()
        result = run_portfolio_backtest(_scores(), prices, index)
        assert result.equity > 1.0  # 单调上涨行情应为正收益
        assert result.index_equity > 1.0
        assert len(result.periods) == 2  # 3 个信号日 → 2 个调仓期

    def test_low_score_excluded(self):
        prices = {"A": _panel(), "B": _panel()}
        result = run_portfolio_backtest(
            _scores(), prices, _panel(), PortfolioConfig(entry_threshold=75.0)
        )
        assert all(p["holdings"] == 1 for p in result.periods)  # 只有 A 入选

    def test_risk_veto(self):
        # A 评分够但被 HIGH 风险否决 → 无持仓，全现金
        scores = {
            d: [("A", 80.0, "HIGH")] for d in (date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 31))
        }
        prices = {"A": _panel()}
        result = run_portfolio_backtest(scores, prices, _panel())
        assert all(p["holdings"] == 0 and p["cash_weight"] == 1.0 for p in result.periods)
        assert result.equity == 1.0  # 现金无收益无成本

    def test_cost_reduces_return(self):
        prices = {"A": _panel(), "B": _panel()}
        no_cost = run_portfolio_backtest(
            _scores(), prices, _panel(),
            PortfolioConfig(commission=0.0, stamp_duty=0.0),
        )
        with_cost = run_portfolio_backtest(_scores(), prices, _panel())
        assert with_cost.equity < no_cost.equity

    def test_execution_after_signal_not_signal_day(self):
        # 信号日 1/31 收盘 100，执行价应为信号后首日 2/1 的 110；
        # 期末价取 t_next（2/28）前最近收盘 121 → 第一期 gross = 10%。
        # 若误用信号日收盘（100）则为 21%。
        prices = {"A": {date(2025, 1, 1): 100.0, date(2025, 1, 31): 100.0,
                        date(2025, 2, 1): 110.0, date(2025, 2, 20): 121.0,
                        date(2025, 2, 28): 121.0, date(2025, 3, 31): 130.0}}
        scores = {date(2025, 1, 31): [("A", 80.0, "NORMAL")],
                  date(2025, 2, 28): [("A", 80.0, "NORMAL")],
                  date(2025, 3, 31): [("A", 80.0, "NORMAL")]}
        result = run_portfolio_backtest(
            scores, prices, {}, PortfolioConfig(max_weight=1.0)
        )
        first = result.periods[0]
        assert abs(first["gross"] - 0.10) < 1e-9  # 不是 21%，证明未用信号日收盘
        assert first["net"] < first["gross"]  # 成本已计入

    def test_insufficient_scores(self):
        result = run_portfolio_backtest(
            {date(2025, 1, 31): [("A", 80.0, "NORMAL")]}, {"A": _panel()}, _panel()
        )
        assert result.equity == 1.0 and result.periods == []

    def test_parameter_sensitivity(self):
        prices = {"A": _panel(), "B": _panel()}
        rows = parameter_sensitivity(_scores(), prices, _panel(), thresholds=[60.0, 75.0])
        assert [r["entry_threshold"] for r in rows] == [60.0, 75.0]
        # 阈值 60 时 A、B 都入选，阈值 75 只选 A；两行情同涨 → 收益相同但持仓数不同
        assert rows[0]["n_periods"] == rows[1]["n_periods"] == 2
