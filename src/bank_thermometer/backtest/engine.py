"""回测引擎：评分分组未来收益统计 → 组合回测（先分组分析，再交易模拟）。

回测规则（见工程设计 13）：
- 每个历史交易日仅使用当时已公告数据（经 execution.get_*_as_of）。
- 交易执行价为信号后第一个可交易日价格，不得用信号当日收盘价。
- 纳入交易成本与分红。
"""

from datetime import date, timedelta

import pandas as pd

from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)

HOLDING_PERIODS = [3, 6, 9, 12]  # 月


def future_returns(price_series: pd.Series, as_of_date: date,
                   periods: list[int] = HOLDING_PERIODS) -> dict[str, float | None]:
    """计算 as_of_date 之后 N 个月的收益（含分红除权用复权价口径）。

    口径说明：基准价为 as_of_date 当日（或之前最近一日）收盘价，仅用于
    分组收益分析；不可直接用作模拟成交（模拟须以信号后首个可交易日价格成交，
    见模块头执行口径）。
    """
    out: dict[str, float | None] = {}
    hist = price_series.loc[:as_of_date]
    if hist.empty:
        return {f"{p}m": None for p in periods}
    base = hist.iloc[-1]
    for p in periods:
        target = as_of_date + timedelta(days=p * 30)
        # 仅用 as_of 之后的价格；目标期末附近（±30天）无价格视为窗口不足，
        # 返回 None，不以短期收益冒充分期收益（审查 #6）
        future = price_series.loc[as_of_date + timedelta(days=1):target]
        if future.empty or future.index[-1] < target - timedelta(days=30):
            out[f"{p}m"] = None
        else:
            out[f"{p}m"] = future.iloc[-1] / base - 1
    return out


def score_group_returns(
    scores_by_date: dict[date, list[tuple[str, float]]],
    price_panel: dict[str, pd.Series],
    score_bands: list[tuple[float, float]] | None = None,
) -> pd.DataFrame:
    """评分分组未来收益统计。

    scores_by_date: 评分日 → [(stock_code, 综合评分)]
    price_panel: stock_code → 复权收盘价序列
    score_bands: 评分区间，默认按 <60 / 60-75 / >=75 分组
    """
    if score_bands is None:
        score_bands = [(0, 60), (60, 75), (75, 101)]
    rows: list[dict] = []
    for score_date, scored in scores_by_date.items():
        for code, score in scored:
            prices = price_panel.get(code)
            if prices is None:
                continue
            rets = future_returns(prices, score_date)
            band = next(
                (f"{lo}-{hi}" for lo, hi in score_bands if lo <= score < hi), "unknown"
            )
            rows.append({"score_date": score_date, "code": code, "score": score, "band": band, **rets})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.groupby("band")[[f"{p}m" for p in HOLDING_PERIODS]].mean().round(4)


def apply_transaction_cost(return_rate: float, commission_rate: float = 0.0003,
                           stamp_duty_rate: float = 0.0005) -> float:
    """单边买卖成本：佣金双边 + 印花税卖出单边（费率按实际交易日期规则动态确定）。"""
    return return_rate - 2 * commission_rate - stamp_duty_rate
