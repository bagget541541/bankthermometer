"""Tushare 适配器骨架：按接口权限决定是否启用。"""

from datetime import date

import pandas as pd

from bank_thermometer.domain.exceptions import CollectorError


class TushareAdapter:
    name = "tushare"

    def __init__(self, token: str) -> None:
        if not token:
            raise CollectorError("Tushare 未配置 TUSHARE_TOKEN")
        import tushare as ts

        ts.set_token(token)
        self._pro = ts.pro_api()

    def get_daily_price(
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        try:
            return self._pro.daily(
                ts_code=self._to_ts_code(stock_code),
                start_date=start_date.strftime("%Y%m%d"),
                end_date=end_date.strftime("%Y%m%d"),
            )
        except Exception as e:
            raise CollectorError(f"Tushare 行情采集失败 {stock_code}: {e}") from e

    def get_valuation(
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        try:
            return self._pro.daily_basic(
                ts_code=self._to_ts_code(stock_code),
                start_date=start_date.strftime("%Y%m%d"),
                end_date=end_date.strftime("%Y%m%d"),
            )
        except Exception as e:
            raise CollectorError(f"Tushare 估值采集失败 {stock_code}: {e}") from e

    def get_financial_report(self, stock_code: str) -> pd.DataFrame:
        raise NotImplementedError("按接口权限补充实现")

    def get_bank_indicators(self, stock_code: str) -> pd.DataFrame:
        raise NotImplementedError("按接口权限补充实现")

    def get_dividend_history(self, stock_code: str) -> pd.DataFrame:
        try:
            return self._pro.dividend(ts_code=self._to_ts_code(stock_code))
        except Exception as e:
            raise CollectorError(f"Tushare 分红采集失败 {stock_code}: {e}") from e

    @staticmethod
    def _to_ts_code(stock_code: str) -> str:
        suffix = ".BJ" if stock_code.startswith(("8", "4")) else (
            ".SZ" if stock_code.startswith(("0", "3")) else ".SH"
        )
        return stock_code + suffix
