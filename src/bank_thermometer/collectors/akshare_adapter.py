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
            df = self._ak.stock_zh_a_hist(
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
        self, stock_code: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        try:
            # 个股历史估值指标（接口名以安装版本为准，需在数据核验时确认）
            df = self._ak.stock_a_indicator_lg(symbol=stock_code)
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 估值采集失败 {stock_code}: {e}") from e

    def get_financial_report(self, stock_code: str) -> pd.DataFrame:
        try:
            df = self._ak.stock_financial_abstract(symbol=stock_code)
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 财务采集失败 {stock_code}: {e}") from e

    def get_bank_indicators(self, stock_code: str) -> pd.DataFrame:
        # 银行经营指标（NIM/不良率/拨备覆盖率等）免费接口覆盖不完整，
        # 首期从财务摘要提取可得字段，其余依赖定期报告人工核验。
        return self.get_financial_report(stock_code)

    def get_dividend_history(self, stock_code: str) -> pd.DataFrame:
        try:
            df = self._ak.stock_fhps_detail(symbol=stock_code)
            return df
        except Exception as e:
            raise CollectorError(f"AKShare 分红采集失败 {stock_code}: {e}") from e
