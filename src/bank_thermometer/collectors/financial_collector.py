"""财务与银行经营指标采集：保留公告日期，防止未来数据泄漏。

数据来源（AKShare 免费接口实测，版本 1.20.70）：
- stock_financial_analysis_indicator（新浪）：ROE(加权)、每股净资产、每股收益、净利润（含报告期，无公告日期）
- stock_financial_analysis_indicator_em（东财，代码带后缀）：银行监管指标
  （净息差/不良率/贷款拨备率/资本充足率），含真实公告日期 NOTICE_DATE

公告日期说明（新浪财务指标）：接口不含公告日期，采用保守估计——
季报/半年报按报告期末 +90 天，年报按 +120 天（年报法定披露截止为次年 4/30，+90 天不保守）。
估计值是"可能的最晚披露日"，用于回测时 data_available_date <= as_of 可保证不早于真实公告日。
"""

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import select

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.processors.normalizer import normalize_stock_code, percent_to_decimal
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import BankIndicators, FinancialReport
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
            # 公告日期保守估计：季报/半年报 +90 天，年报 +120 天
            # （年报法定披露截止为次年 4/30，+90 天不保守，会导致未来数据泄漏，审查 #9）
            announcement = period + timedelta(days=120 if period.month == 12 else 90)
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
                    # 口径说明（审查 #34）：新浪财务接口取"扣除非经常性损益后的净利润"，
                    # net_profit 字段实际存扣非口径；增长计算（PROFIT_GROWTH）亦基于该口径
                    net_profit=_num(row.get("扣除非经常性损益后的净利润(元)")),
                    source=f"{adapter.name}:financial_indicator(公告日期为估计值)",
                    data_version=1,
                )
            )
            inserted += 1
    logger.info("财务入库 %s：%d 条新增", stock_code, inserted)
    return inserted


def collect_bank_indicators(stock_code: str, adapter: AkshareAdapter | None = None) -> int:
    """银行专属经营指标（东财 F10）：NIM/不良率/拨备覆盖率/贷款拨备率/资本充足率。

    幂等：stock_code + report_period 唯一。NOTICE_DATE 为真实公告日期，防未来数据泄漏。
    """
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_bank_indicators(stock_code)
    if raw is None or raw.empty:
        logger.warning("经营指标采集为空 %s", stock_code)
        return 0

    inserted = 0
    with connection.session_scope() as session:
        existing = {
            (r.stock_code, r.report_period)
            for r in session.execute(
                select(BankIndicators).filter(BankIndicators.stock_code == stock_code)
            ).scalars()
        }
        for _, row in raw.iterrows():
            period = _date_or_none(row.get("REPORT_DATE"))
            notice = _date_or_none(row.get("NOTICE_DATE"))
            if period is None or notice is None:
                continue
            if (stock_code, period) in existing:
                continue
            npl = _num(row.get("NONPERLOAN"))
            loans = _num(row.get("GROSSLOANS"))
            np_loan = _num(row.get("NON_PERFORMING_LOAN"))
            lpr_pct = _num(row.get("LOAN_PROVISION_RATIO"))
            # 拨备覆盖率 = 贷款拨备率 × 贷款总额 / 不良贷款余额（LOAN_ADVANCES 为贷款和垫款总额，非损失准备）
            prov_cov = (
                (lpr_pct / 100.0) * loans / np_loan
                if lpr_pct and loans and np_loan else None
            )
            session.add(
                BankIndicators(
                    stock_code=stock_code,
                    report_period=period,
                    announcement_date=notice,
                    data_available_date=notice,
                    nim=percent_to_decimal(_num(row.get("NET_INTEREST_MARGIN"))),
                    npl_ratio=percent_to_decimal(npl),
                    provision_coverage=prov_cov,
                    loan_provision_ratio=percent_to_decimal(lpr_pct),
                    capital_adequacy_ratio=percent_to_decimal(_num(row.get("NEWCAPITALADER"))),
                    source=f"{adapter.name}:analysis_indicator_em",
                )
            )
            inserted += 1
    logger.info("经营指标入库 %s：%d 条新增", stock_code, inserted)
    return inserted


def _date_or_none(value):
    d = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(d) else d.date()


def _num(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)

