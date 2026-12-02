"""Tushare 适配器（补充数据源）。

权限以账户实际开通状态为准：120 积分支持 daily 未复权日线；
daily_basic / adj_factor 按官方文档至少需要 2000 积分。
以下为此前账户的补充接口实测记录（不代表 120 积分标准权限）：
- dividend 分红（含除权除息日、实施进度）
- daily_basic 每日指标（pb/pe_ttm/dv_ttm 股息率TTM）
- trade_cal 交易日历、cn_gdp 等宏观

无权限接口：fina_indicator / income / balancesheet（需更高积分）。
注意：api.waditu.com 为国内直连，必须绕过本机代理。
"""

import os
from datetime import date

import pandas as pd

from bank_thermometer.domain.exceptions import CollectorError


def _disable_proxy() -> None:
    """将 Tushare 主机加入 NO_PROXY 直连名单，不再全局清空代理变量（审查 #30）。

    原实现直接 pop HTTP(S)_PROXY，会破坏同进程内其他采集器的代理设置；
    api.waditu.com 为国内直连，仅需对其绕过代理。
    """
    existing = os.environ.get("NO_PROXY", "")
    hosts = {h.strip() for h in existing.split(",") if h.strip()}
    hosts.update({"api.waditu.com", "waditu.com"})
    os.environ["NO_PROXY"] = ",".join(sorted(hosts))


class TushareAdapter:
    name = "tushare"

    def __init__(self, token: str) -> None:
        if not token:
            raise CollectorError("Tushare 未配置 TUSHARE_TOKEN")
        _disable_proxy()
        import tushare as ts

        # 直接传参，避免 set_token 向用户主目录写入 tk.csv 凭据缓存。
        self._pro = ts.pro_api(token)

    def get_daily_price(
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        try:
            df = self._pro.daily(
                ts_code=self._to_ts_code(stock_code),
                start_date=start_date.strftime("%Y%m%d"),
                end_date=end_date.strftime("%Y%m%d"),
            )
            # 与 AKShare 保持一致：成交量为手，成交额统一人民币元。
            df = df.rename(columns={"vol": "volume"}).copy()
            if "amount" in df.columns:
                df["amount"] = pd.to_numeric(df["amount"], errors="coerce") * 1000
            return df
        except Exception as e:
            raise CollectorError(f"Tushare 行情采集失败 {stock_code}: {e}") from e

    def get_valuation(
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        """每日基本指标：pb / pe_ttm / dv_ttm(股息率TTM, %)。"""
        try:
            df = self._pro.daily_basic(
                ts_code=self._to_ts_code(stock_code),
                start_date=start_date.strftime("%Y%m%d"),
                end_date=end_date.strftime("%Y%m%d"),
                fields="ts_code,trade_date,pb,pe_ttm,dv_ttm",
            )
            df = df.rename(columns={"dv_ttm": "dividend_yield"})
            # dv_ttm 为百分数口径，统一转小数
            if "dividend_yield" in df.columns:
                df["dividend_yield"] = pd.to_numeric(df["dividend_yield"], errors="coerce") / 100.0
            return df
        except Exception as e:
            raise CollectorError(f"Tushare 估值采集失败 {stock_code}: {e}") from e

    def get_financial_report(self, stock_code: str, start_year: str = "2020") -> pd.DataFrame:
        raise CollectorError(
            "fina_indicator/income 需更高积分权限，财务指标请用 AKShare 适配器"
        )

    def get_bank_indicators(self, stock_code: str) -> pd.DataFrame:
        raise CollectorError("银行专属经营指标需更高积分权限，待人工导入或升级积分")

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
