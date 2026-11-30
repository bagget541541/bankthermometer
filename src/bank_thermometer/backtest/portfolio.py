"""组合策略回测（Sprint 6.5/6.6）：月度调仓、交易成本、基准比较、参数稳定性。

口径（见工程设计 13）：
- 调仓信号日 = 历史月末评分日；执行价为信号日之后第一个可交易日收盘价，
  不得用信号当日收盘价（与 engine.future_returns 的分析口径相区分）。
- 候选池：综合评分 >= entry_threshold 且风险等级未被否决（HIGH/DATA_INVALID 不入选）。
- 权重：等权，单只上限 max_weight（decision_rules.single_stock_max=0.25），
  超出部分与未成交候选归现金。
- 交易成本：换手 Σ|Δw| × (佣金 + 印花税/2)——买入付佣金、卖出付佣金+印花税，
  两侧平均摊到单边换手。
"""

from dataclasses import dataclass, field
from datetime import date

from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class PortfolioConfig:
    entry_threshold: float = 75.0
    max_weight: float = 0.25
    commission: float = 0.0003
    stamp_duty: float = 0.0005
    veto_levels: tuple[str, ...] = ("HIGH", "DATA_INVALID")


@dataclass
class PortfolioResult:
    equity: float = 1.0
    index_equity: float = 1.0
    max_drawdown: float = 0.0
    periods: list[dict] = field(default_factory=list)

    @property
    def total_return(self) -> float:
        return self.equity - 1.0

    @property
    def index_return(self) -> float:
        return self.index_equity - 1.0


def _first_after(series: "dict[date, float]", d: date) -> tuple[date, float] | None:
    later = [(dt, p) for dt, p in series.items() if dt > d]
    return min(later)[0:2] if later else None


def _last_at_or_before(series: "dict[date, float]", d: date) -> tuple[date, float] | None:
    earlier = [(dt, p) for dt, p in series.items() if dt <= d]
    return max(earlier)[0:2] if earlier else None


def _target_weights(
    candidates: list[tuple[str, float]], config: PortfolioConfig
) -> dict[str, float]:
    """等权 + 单只上限；超上限部分归现金。"""
    if not candidates:
        return {}
    weight = min(1.0 / len(candidates), config.max_weight)
    return {code: weight for code, _ in candidates}


def run_portfolio_backtest(
    scores_by_date: dict[date, list[tuple[str, float, str | None]]],
    price_panel: dict[str, dict[date, float]],
    index_prices: dict[date, float],
    config: PortfolioConfig | None = None,
) -> PortfolioResult:
    """按月末评分日逐期调仓，返回组合与基准的累计结果。

    scores_by_date: 评分日 → [(stock_code, 综合评分, 风险等级)]
    price_panel: stock_code → {trade_date: 收盘价}
    index_prices: 基准（银行指数）{trade_date: 收盘价}
    """
    config = config or PortfolioConfig()
    result = PortfolioResult()
    prev_weights: dict[str, float] = {}
    peak = 1.0

    rebal_dates = sorted(d for d, rows in scores_by_date.items() if rows)
    if len(rebal_dates) < 2:
        logger.warning("可用评分日不足 2 个，无法回测")
        return result

    for t, t_next in zip(rebal_dates, rebal_dates[1:]):
        candidates = [
            (code, score)
            for code, score, risk in scores_by_date[t]
            if score >= config.entry_threshold
            and (risk is None or risk not in config.veto_levels)
            and code in price_panel
        ]
        weights = _target_weights(candidates, config)

        gross = 0.0
        for code, weight in list(weights.items()):
            entry = _first_after(price_panel[code], t)
            if entry is None:  # 信号后无行情，权重落现金
                weights.pop(code)
                continue
            exit_point = _last_at_or_before(price_panel[code], t_next)
            if exit_point is None or exit_point[0] < entry[0]:
                gross += 0.0
                continue
            gross += weight * (exit_point[1] / entry[1] - 1.0)

        turnover = sum(
            abs(w - prev_weights.get(code, 0.0)) for code, w in weights.items()
        ) + sum(w for code, w in prev_weights.items() if code not in weights)
        cost = turnover * (config.commission + config.stamp_duty / 2)

        result.equity *= 1.0 + gross - cost
        prev_weights = weights

        idx_entry = _last_at_or_before(index_prices, t)
        idx_exit = _last_at_or_before(index_prices, t_next)
        idx_ret = (
            idx_exit[1] / idx_entry[1] - 1.0 if idx_entry and idx_exit else 0.0
        )
        result.index_equity *= 1.0 + idx_ret

        result.periods.append(
            {
                "signal_date": t,
                "next_date": t_next,
                "holdings": len(weights),
                "cash_weight": round(1.0 - sum(weights.values()), 4),
                "gross": round(gross, 6),
                "cost": round(cost, 6),
                "net": round(gross - cost, 6),
                "index": round(idx_ret, 6),
                "equity": round(result.equity, 6),
            }
        )
        peak = max(peak, result.equity)
        if peak > 0:
            result.max_drawdown = min(result.max_drawdown, result.equity / peak - 1.0)

    return result


def parameter_sensitivity(
    scores_by_date: dict[date, list[tuple[str, float, str | None]]],
    price_panel: dict[str, dict[date, float]],
    index_prices: dict[date, float],
    thresholds: list[float] = (60.0, 70.0, 75.0, 80.0),
) -> list[dict]:
    """Sprint 6.6：入场阈值网格下的结果对比（参数稳定性检查）。"""
    rows = []
    for threshold in thresholds:
        cfg = PortfolioConfig(entry_threshold=threshold)
        r = run_portfolio_backtest(scores_by_date, price_panel, index_prices, cfg)
        rows.append(
            {
                "entry_threshold": threshold,
                "total_return": round(r.total_return, 4),
                "index_return": round(r.index_return, 4),
                "excess": round(r.total_return - r.index_return, 4),
                "max_drawdown": round(r.max_drawdown, 4),
                "n_periods": len(r.periods),
            }
        )
    return rows
