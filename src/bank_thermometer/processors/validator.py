"""数据质量校验规则（见工程设计 7.2）。"""

import pandas as pd

from bank_thermometer.domain.exceptions import DataValidationError


def validate_daily_price(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """返回 (合格数据, 异常记录描述列表)。不修改原数据的有校值。"""
    issues: list[str] = []
    if df.empty:
        return df, ["数据为空"]
    out = df.copy()
    for col in ("close", "close_price"):
        if col in out.columns:
            bad = pd.to_numeric(out[col], errors="coerce") <= 0
            if bad.any():
                issues.append(f"{col} 存在非正值 {int(bad.sum())} 条")
                out = out[~bad.fillna(True)]
    if {"high", "low"}.issubset(out.columns):
        bad = out["high"] < out["low"]
        if bad.any():
            issues.append(f"最高价低于最低价 {int(bad.sum())} 条")
            out = out[~bad]
    if "volume" in out.columns:
        bad = pd.to_numeric(out["volume"], errors="coerce") < 0
        if bad.any():
            issues.append(f"成交量为负 {int(bad.sum())} 条")
            out = out[~bad.fillna(True)]
    return out, issues


def validate_financial(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    issues: list[str] = []
    if "report_period" in df.columns and df.empty is False:
        valid_periods = {3, 6, 9, 12}
        months = pd.to_datetime(df["report_period"], errors="coerce").dt.month
        bad = ~months.isin(valid_periods) | months.isna()
        if bad.any():
            issues.append(f"报告期不符合披露规则 {int(bad.sum())} 条")
    if "bvps" in df.columns:
        bad = pd.to_numeric(df["bvps"], errors="coerce") < 0
        if bad.any():
            issues.append(f"净资产为负 {int(bad.fillna(False).sum())} 条")
    return df, issues


def validate_dividend(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    issues: list[str] = []
    if "dividend_per_share" in df.columns:
        bad = pd.to_numeric(df["dividend_per_share"], errors="coerce") < 0
        if bad.any():
            issues.append(f"每股分红为负 {int(bad.fillna(False).sum())} 条")
    if {"record_date", "ex_dividend_date"}.issubset(df.columns):
        ex = pd.to_datetime(df["ex_dividend_date"], errors="coerce")
        rec = pd.to_datetime(df["record_date"], errors="coerce")
        bad = (ex < rec) & ex.notna() & rec.notna()
        if bad.any():
            issues.append(f"除权除息日早于股权登记日 {int(bad.fillna(False).sum())} 条")
    return df, issues


def require_columns(df: pd.DataFrame, columns: list[str], context: str) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise DataValidationError(f"{context} 缺失必需字段: {missing}")
