"""AKShare 数据适配器。

注意：AKShare 接口可能调整，字段口径必须经过 normalizer 标准化后才能入库。
所有失败抛出 CollectorError，由采集任务统一重试。
"""

from datetime import date

import pandas as pd

from bank_thermometer.domain.exceptions import CollectorError
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


class AkshareAdapter:
    name = "akshare"

    def __init__(self) -> None:
        import akshare as ak  # 延迟导入，避免未安装时影响其他模块

        self._ak = ak

    def get_daily_price(
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        try:
            # AKShare 1.20.46 起 stock_zh_a_hist 更名为 stock_zh_a_hist_em
            df = self._ak.stock_zh_a_hist_em(
                symbol=stock_code,
                period="daily",
                start_date=start_date.strftime("%Y%m%d"),
                end_date=end_date.strftime("%Y%m%d"),
                adjust="",  # 不复权；复权因子单独获取
            )
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 行情采集失败 {stock_code}: {e}") from e

    def get_valuation(
        self, stock_code: str, start_date: date | None = None, end_date: date | None = None
    ) -> pd.DataFrame:
        """百度个股估值：市净率必取；股息率指标部分代码不可用，失败置空列。

        全历史返回，日期过滤在入库侧完成。
        """
        try:
            pb = self._ak.stock_zh_valuation_baidu(
                symbol=stock_code, indicator="市净率", period="全部"
            )
            df = pb.rename(columns={"value": "pb", "date": "trade_date"})
            try:
                dy = self._ak.stock_zh_valuation_baidu(
                    symbol=stock_code, indicator="股息率", period="全部"
                )
                df = pd.merge(df, dy.rename(columns={"value": "dividend_yield",
                                                   "date": "trade_date"}),
                              on="trade_date", how="left")
            except Exception:
                logger.warning("股息率指标不可用 %s，置空列", stock_code)
                df["dividend_yield"] = None
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 估值采集失败 {stock_code}: {e}") from e

    def get_financial_report(self, stock_code: str, start_year: str = "2020") -> pd.DataFrame:
        try:
            # 逐期财务指标（含报告期"日期"列、加权ROE、每股净资产、EPS、净利润）
            df = self._ak.stock_financial_analysis_indicator(
                symbol=stock_code, start_year=start_year
            )
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 财务采集失败 {stock_code}: {e}") from e

    def get_bank_indicators(self, stock_code: str) -> pd.DataFrame:
        # 银行经营指标（NIM/不良率/拨备覆盖率等）免费接口覆盖不完整，
        # 首期从财务摘要提取可得字段，其余依赖定期报告人工核验。
        return self.get_financial_report(stock_code)

    def get_bank_indicators(self, stock_code: str, indicator: str = "按报告期") -> pd.DataFrame:
        """东财 F10 银行监管指标：不良率/拨备/资本充足率/净息差等（含真实公告日期 NOTICE_DATE）。"""
        try:
            df = self._ak.stock_financial_analysis_indicator_em(
                symbol=f"{stock_code}.SH" if stock_code.startswith("6") else
                       f"{stock_code}.SZ" if stock_code.startswith(("0", "3")) else
                       f"{stock_code}.BJ",
                indicator=indicator,
            )
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 银行指标采集失败 {stock_code}: {e}") from e

    def get_index_daily(self, index_code: str, start_date: date, end_date: date) -> pd.DataFrame:
        """指数日线（如中证银行 399986）。AKShare 1.20.44 起 index_zh_a_hist 更名。"""
        try:
            return self._ak.index_zh_hist_em(
                symbol=index_code, period="daily",
                start_date=start_date.strftime("%Y%m%d"),
                end_date=end_date.strftime("%Y%m%d"),
            )
        except Exception as e:
            raise CollectorError(f"AKShare 指数采集失败 {index_code}: {e}") from e

    def get_cn10y_yield(self, start_date: date) -> pd.DataFrame:
        """10年期中国国债收益率（%，%列）。1.20.41 起 bond_zh_us_rate 更名。"""
        try:
            return self._ak.bond_zh_us_yield_em(start_date=start_date.strftime("%Y%m%d"))
        except Exception as e:
            raise CollectorError(f"AKShare 国债收益率采集失败: {e}") from e

    def get_dividend_history(self, stock_code: str) -> pd.DataFrame:
        try:
            # AKShare 更名：stock_fhps_detail → stock_fhps_detail_em
            df = self._ak.stock_fhps_detail_em(symbol=stock_code)
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 分红采集失败 {stock_code}: {e}") from e
