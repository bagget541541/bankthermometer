"""Sprint 6 单元测试：回测引擎与防未来数据泄漏。"""

import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from bank_thermometer.backtest.engine import (
    apply_transaction_cost,
    future_returns,
    score_group_returns,
)
from bank_thermometer.backtest.execution import assert_no_lookahead


class TestLookahead:
    def test_assert_raises_on_future_announcement(self):
        with pytest.raises(ValueError, match="未来数据泄漏"):
            assert_no_lookahead(date(2026, 5, 1), date(2026, 4, 30))

    def test_passes_on_past_announcement(self):
        assert_no_lookahead(date(2026, 4, 1), date(2026, 4, 30))


class TestFutureReturns:
    def _panel(self):
        start = date(2026, 1, 1)
        dates = [start + timedelta(days=i) for i in range(400)]
        prices = pd.Series([100.0 + i for i in range(400)], index=dates)
        return prices

    def test_3m_and_12m(self):
        panel = self._panel()
        # 样本覆盖到 2027-02-04，12 个月窗口完整（审查 #6 修复后的口径）
        rets = future_returns(panel, date(2026, 1, 15))
        assert rets["3m"] is not None
        assert rets["12m"] is not None
        assert rets["12m"] > rets["3m"]  # 单调上涨序列

    def test_insufficient_window_returns_none(self):
        # 审查 #6：目标期不足时返回 None，不得用短期收益冒充分期收益
        panel = self._panel()
        rets = future_returns(panel, date(2026, 6, 1))
        assert rets["3m"] is not None
        assert rets["12m"] is None

    def test_empty_panel(self):
        rets = future_returns(pd.Series(dtype=float), date(2026, 6, 1))
        assert rets["3m"] is None


class TestScoreGroups:
    def test_grouping(self):
        start = date(2026, 1, 1)
        dates = [start + timedelta(days=i) for i in range(400)]
        prices = pd.Series([100.0 + i for i in range(400)], index=dates)
        scores = {date(2026, 6, 1): [("A", 80), ("B", 50)]}
        df = score_group_returns(scores, {"A": prices, "B": prices})
        assert set(df.index) == {"0-60", "75-101"}


class TestCost:
    def test_cost_reduces_return(self):
        assert apply_transaction_cost(0.10) == pytest.approx(0.10 - 0.0006 - 0.0005)
