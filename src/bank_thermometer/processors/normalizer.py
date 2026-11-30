"""数据标准化：所有数据入库前统一口径（见工程设计 7.1）。

- 比例字段统一小数存储：1.65% → 0.0165
- 金额统一人民币元
- 股票代码统一六位字符串
- 日期统一 date 类型
"""

import pandas as pd


def normalize_stock_code(code: str) -> str:
    """统一为六位字符串代码。"""
    code = str(code).strip().split(".")[0]
    return code.zfill(6)


def percent_to_decimal(value: float | None, is_percent: bool = True) -> float | None:
    """百分数转小数：1.65 表示 1.65% → 0.0165。

    口径由调用方按数据源列语义显式指定，不按数值大小猜测：
    - is_percent=True：源值为百分数口径（如列名带“(%)”），除以 100；负数同样处理
    - is_percent=False：源值已是小数，原样返回
    """
    if value is None or pd.isna(value):
        return None
    value = float(value)
    return value / 100.0 if is_percent else value


def normalize_dates(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    return df


def normalize_units(df: pd.DataFrame, percent_columns: list[str]) -> pd.DataFrame:
    """统一比例字段为小数口径（传入列须为百分数口径）。"""
    for col in percent_columns:
        if col in df.columns:
            df[col] = df[col].apply(lambda v: percent_to_decimal(v, is_percent=True))
    return df


def normalize_amount_to_yuan(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """金额列统一为元并数值化（审查 #29）。

    当前各数据源金额列均为元口径，本函数只做 to_numeric 数值化（脏值置空），
    不做单位换算；若未来接入万元/亿元口径的源，须由采集层先行换算为元再入库。
    """
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce") 
    return df
