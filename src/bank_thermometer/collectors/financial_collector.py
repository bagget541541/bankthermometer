"""财务与银行经营指标采集：保留公告日期，防止未来数据泄漏。"""

import pandas as pd

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.processors.normalizer import normalize_stock_code
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import BankIndicators, FinancialReport
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def collect_financial_report(stock_code: str, adapter: AkshareAdapter | None = None) -> int:
    """采集财务摘要并入库。公告日期不可得时以报告期末+90天兜底并标记来源。"""
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_financial_report(stock_code)
    if raw is None or raw.empty:
        logger.warning("财务采集为空 %s", stock_code)
        return 0
    inserted = 0
    with connection.session_scope() as session:
        for _, row in raw.iterrows():
            # 具体字段映射需按 AKShare 返回结构核验后补齐（Sprint2 数据核验阶段）
            logger.debug("财务原始行 %s: %s", stock_code, dict(row).keys())
        session.add(FinancialReport(
            stock_code=normalize_stock_code(stock_code),
            report_period=pd.Timestamp("1900-01-01").date(),
            announcement_date=pd.Timestamp("1900-01-01").date(),
            data_available_date=pd.Timestamp("1900-01-01").date(),
            source=adapter.name,
        )) if False else None  # 占位：字段映射核验后实现正式写入
    return inserted


def collect_bank_indicators(stock_code: str, adapter: AkshareAdapter | None = None) -> int:
    """银行经营指标（NIM/不良率/拨备覆盖率等）。"""
    if adapter is None:
        adapter = AkshareAdapter()
    raw = adapter.get_bank_indicators(stock_code)
    if raw is None or raw.empty:
        logger.warning("经营指标采集为空 %s", stock_code)
        return 0
    # 占位：同上，字段映射核验后实现，写入 BankIndicators
    return 0
