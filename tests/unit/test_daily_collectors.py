"""验证混合数据源单位、真实入库幂等性与失败退出。"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy import create_engine, select

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from bank_thermometer.collectors import price_collector, valuation_collector
from bank_thermometer.collectors.tushare_adapter import TushareAdapter
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import Base, DailyPrice, Valuation


@pytest.fixture
def database(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(connection, "get_engine", lambda: engine)
    yield engine
    engine.dispose()


def test_tushare_units_and_idempotent_storage(database):
    adapter = TushareAdapter.__new__(TushareAdapter)
    adapter._pro = SimpleNamespace(daily=lambda **kwargs: pd.DataFrame({
        "trade_date": ["20261201", "20261201"], "close": [40.5, 40.5],
        "vol": [120, 120], "amount": [1234.56, 1234.56],
    }))
    day = date(2026, 12, 1)
    assert price_collector.collect_daily_price("600036.SH", day, day, adapter) == 1
    assert price_collector.collect_daily_price("600036", day, day, adapter) == 0
    with connection.session_scope() as session:
        row = session.execute(select(DailyPrice)).scalar_one()
        assert row.stock_code == "600036"
        assert float(row.amount) == pytest.approx(1234560)
        assert float(row.volume) == 120  # 两个数据源均为手
        assert row.adj_factor is None  # 120 积分不请求复权因子
        assert row.source == "tushare"


def test_bad_price_rolls_back(database):
    adapter = SimpleNamespace(name="fake", get_daily_price=lambda *args: pd.DataFrame({
        "trade_date": ["20261201", "20261202"], "close": [40, None],
    }))
    with pytest.raises(ValueError):
        price_collector.collect_daily_price("600036", date(2026, 12, 1), date(2026, 12, 2), adapter)
    with connection.session_scope() as session:
        assert session.query(DailyPrice).count() == 0


def test_pb_window_duplicates_invalid_and_preserve_existing(database):
    adapter = SimpleNamespace(name="akshare", get_valuation=lambda *args: pd.DataFrame({
        "trade_date": ["2026-11-30", "2026-12-01", "2026-12-01", "2026-12-02", "bad"],
        "pb": [0.5, 0.6, 0.9, None, 0.7], "dividend_yield": [5] * 5,
    }))
    start, end = date(2026, 12, 1), date(2026, 12, 2)
    assert valuation_collector.collect_valuation("600036", start, end, adapter) == 1
    assert valuation_collector.collect_valuation("600036", start, end, adapter) == 0
    with connection.session_scope() as session:
        row = session.execute(select(Valuation)).scalar_one()
        assert float(row.pb) == pytest.approx(0.6)
        assert row.dividend_yield is None


def test_daily_failure_still_collects_pb_and_returns_nonzero(monkeypatch):
    path = Path(__file__).resolve().parents[2] / "scripts" / "update_daily.py"
    spec = importlib.util.spec_from_file_location("update_daily_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "load_banks", lambda: {"banks": [{"stock_code": "600036", "stock_name": "招行"}]})
    monkeypatch.setattr(module, "create_adapter", lambda kind: SimpleNamespace(name=kind))
    monkeypatch.setattr(module, "with_retry", lambda fn, **kwargs: fn())
    def fail(*args):
        raise RuntimeError("network unavailable")
    monkeypatch.setattr(module, "collect_daily_price", fail)
    calls = []
    monkeypatch.setattr(module, "collect_valuation", lambda *args: calls.append("pb") or 1)
    monkeypatch.setattr(module, "backfill_dividend_yield", lambda *args: 0)
    assert module.main() == 1
    assert calls == ["pb"]
