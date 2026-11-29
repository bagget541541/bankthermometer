"""财务与银行经营指标采集：保留公告日期，防止未来数据泄漏。

数据来源（AKShare 免费接口实测，版本 1.20.70）：
- stock_financial_analysis_indicator：ROE(加权)、每股净资产、每股收益、净利润（含报告期）
- 银行专属指标（净息差/不良率/拨备覆盖率/资本充足率）免费接口不覆盖，
  需 Tushare 或人工从定期报告导入。

公告日期说明：该接口不含公告日期，采用报告期末+90天作为保守估计
（真实公告只可能早于该日期，用于评分时会晚于实际可用时间，不会引入未来数据）。
"""

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import select

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.processors.normalizer import normalize_stock_code, percent_to_decimal
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import FinancialReport
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def collect_financial_report(stock_code: str, start_year: str = "2020",
                             adapter: AkshareAdapter | None = None) -> int:
    """采集财务指标并入库（幂等：stock_code + report_period + data_version 唯一）。"""
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_financial_report(stock_code)
    if raw is None or raw.empty:
        logger.warning("财务采集为空 %s", stock_code)
        return 0

    df = raw.copy()
    df["report_period"] = pd.to_datetime(df["日期"], errors="coerce").dt.date
    df = df.dropna(subset=["report_period"])

    inserted = 0
    with connection.session_scope() as session:
        existing = {
            (r.stock_code, r.report_period, r.data_version)
            for r in session.execute(
                select(FinancialReport).filter(FinancialReport.stock_code == stock_code)
            ).scalars()
        }
        for _, row in df.iterrows():
            period = row["report_period"]
            # 公告日期保守估计：报告期末+90天
            announcement = period + timedelta(days=90)
            if (stock_code, period, 1) in existing:
                continue
            session.add(
                FinancialReport(
                    stock_code=stock_code,
                    report_period=period,
                    announcement_date=announcement,
                    data_available_date=announcement,
                    roe=percent_to_decimal(_num(row.get("加权净资产收益率(%)"))),
                    bvps=_num(row.get("每股净资产_调整后(元)")),
                    eps=_num(row.get("摊薄每股收益(元)")),
                    net_profit=_num(row.get("扣除非经常性损益后的净利润(元)")),
                    source=f"{adapter.name}:financial_indicator(公告日期为估计值)",
                    data_version=1,
                )
            )
            inserted += 1
    logger.info("财务入库 %s：%d 条新增", stock_code, inserted)
    return inserted


def collect_bank_indicators(stock_code: str, adapter: AkshareAdapter | None = None) -> int:
    """银行专属经营指标（NIM/不良率/拨备覆盖率/资本充足率）。

    AKShare 免费接口不覆盖，待 Tushare Token 或人工从定期报告导入后实现。
    """
    logger.info("银行专属经营指标暂无免费接口覆盖 %s，跳过（待 Tushare 或人工导入）", stock_code)
    return 0


def _num(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)
