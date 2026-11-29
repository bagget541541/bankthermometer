"""数据源适配器基类：上层业务只依赖此接口，不直接依赖 AKShare/Tushare。"""

from datetime import date
from typing import Protocol

import pandas as pd


class BaseDataAdapter(Protocol):
    """统一数据接口约定。所有返回 DataFrame 均为标准化前的原始口径，
    标准化由 processors.normalizer 完成。"""

    name: str

    def get_daily_price(
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        """列: trade_date, open, high, low, close, volume, amount, adj_factor"""
        raise NotImplementedError

    def get_valuation(
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        """列: trade_date, pb, pe, market_cap, bvps, dividend_yield"""
        raise NotImplementedError

    def get_financial_report(self, stock_code: str) -> pd.DataFrame:
        """列: report_period, announcement_date, revenue, net_profit, roe, bvps ..."""
        raise NotImplementedError

    def get_bank_indicators(self, stock_code: str) -> pd.DataFrame:
        """列: report_period, announcement_date, nim, npl_ratio, provision_coverage ..."""
        raise NotImplementedError

    def get_dividend_history(self, stock_code: str) -> pd.DataFrame:
        """列: fiscal_year, dividend_per_share, ex_dividend_date, dividend_status ..."""
        raise NotImplementedError
