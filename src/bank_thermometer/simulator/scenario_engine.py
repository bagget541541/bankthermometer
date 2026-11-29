"""收益情景模拟：目标价 = 未来BVPS × 目标PB（见工程设计 12）。

情景分析，不是价格预测。
"""

import pandas as pd


def target_price(future_bvps: float, target_pb: float) -> float:
    return future_bvps * target_pb


def total_return(buy_price: float, target: float, dividend_per_share: float) -> float:
    """总收益率 =（目标价 − 买入价 + 分红）/ 买入价。"""
    if buy_price <= 0:
        raise ValueError("买入价格必须大于0")
    return (target - buy_price + dividend_per_share) / buy_price


def annualized_return(total: float, holding_months: int) -> float:
    if holding_months <= 0:
        raise ValueError("持有期限必须为正")
    return (1 + total) ** (12 / holding_months) - 1


def run_scenarios(
    buy_price: float,
    holding_months: int,
    future_bvps: float,
    target_pb: float,
    dividend_per_share: float,
    pb_low: float | None = None,
    pb_high: float | None = None,
) -> pd.DataFrame:
    """悲观/中性/乐观三情景。

    默认以目标PB为中性；可传入历史低/高分位PB约束乐观与悲观边界，
    不机械使用历史最高PB作为乐观目标。
    """
    neutral_pb = target_pb
    low_pb = pb_low if pb_low is not None else target_pb * 0.8
    high_pb = pb_high if pb_high is not None else target_pb * 1.2

    rows = []
    for name, pb in (("悲观", low_pb), ("中性", neutral_pb), ("乐观", high_pb)):
        price = future_bvps * pb
        t = total_return(buy_price, price, dividend_per_share)
        rows.append(
            {
                "情景": name,
                "目标PB": pb,
                "目标价格": round(price, 2),
                "资本利得": round(price - buy_price, 2),
                "分红收益": dividend_per_share,
                "总收益率": f"{t:.2%}",
                "年化收益率": f"{annualized_return(t, holding_months):.2%}",
            }
        )
    return pd.DataFrame(rows)
