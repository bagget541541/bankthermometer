"""宏观数据采集：10年期国债收益率、LPR 等。

关键规则：观察期与发布日期不得混淆（release_date / data_available_date 分开记录）。
"""

import pandas as pd

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.processors.normalizer import normalize_dates
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import MacroIndicators
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


def collect_macro(indicator_code: str, raw: pd.DataFrame,
                  date_col: str = "日期", value_col: str = "值",
                  release_date_col: str | None = None) -> int:
    """通用宏观指标入库。raw 列需包含观察日期与数值。"""
    if raw is None or raw.empty:
        logger.warning("宏观采集为空 %s", indicator_code)
        return 0
    df = normalize_dates(raw.copy(), [date_col, release_date_col or ""])
    inserted = 0
    with connection.session_scope() as session:
        existing = {
            (r.indicator_code, r.observation_date)
            for r in session.query(MacroIndicators.indicator_code,
                                   MacroIndicators.observation_date)
            .filter(MacroIndicators.indicator_code == indicator_code)
            .all()
        }
        for _, row in df.iterrows():
            obs = row.get(date_col)
            if obs is None or (indicator_code, obs) in existing:
                continue
            session.add(
                MacroIndicators(
                    indicator_code=indicator_code,
                    observation_date=obs,
                    release_date=row.get(release_date_col) if release_date_col else None,
                    data_available_date=row.get(release_date_col) if release_date_col else obs,
                    indicator_value=_num(row.get(value_col)),
                    source="akshare",
                )
            )
            inserted += 1
    logger.info("宏观入库 %s：%d 条新增", indicator_code, inserted)
    return inserted


def _num(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)
