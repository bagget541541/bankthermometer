"""组合策略回测（Sprint 6.5/6.6）：读取历史评分与行情，月度调仓模拟并输出报告。

读取 bank_score 月末评分（含风险等级）+ daily_price 收盘价（含银行指数 399986），
按 configs/decision_rules.yaml 的仓位约束做组合模拟，输出 Markdown 报告到
docs/reports/portfolio_backtest.md，含入场阈值参数稳定性对比。

用法：python scripts/run_portfolio_backtest.py
"""

import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import select  # noqa: E402

from bank_thermometer.backtest.portfolio import (  # noqa: E402
    PortfolioConfig,
    parameter_sensitivity,
    run_portfolio_backtest,
)
from bank_thermometer.config.loader import load_decision_rules  # noqa: E402
from bank_thermometer.repositories import connection  # noqa: E402
from bank_thermometer.repositories.models import BankScore, DailyPrice  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)

INDEX_CODE = "399986"  # 银行指数，存于 daily_price


def _load_data(session) -> tuple[dict, dict, dict]:
    """返回 (scores_by_date, price_panel, index_prices)。"""
    score_rows = session.execute(
        select(BankScore.score_date, BankScore.stock_code, BankScore.total_score, BankScore.risk_level)
        .where(BankScore.total_score.isnot(None))
        .order_by(BankScore.score_date.asc())
    ).all()
    price_rows = session.execute(
        select(DailyPrice.stock_code, DailyPrice.trade_date, DailyPrice.close_price)
        .where(DailyPrice.close_price.isnot(None))
        .order_by(DailyPrice.trade_date.asc())
    ).all()

    scores_by_date: dict[date, list[tuple[str, float, str | None]]] = defaultdict(list)
    for sd, code, total, risk in score_rows:
        scores_by_date[sd].append((code, float(total), risk))

    price_panel: dict[str, dict[date, float]] = defaultdict(dict)
    index_prices: dict[date, float] = {}
    for code, td, close in price_rows:
        if code == INDEX_CODE:
            index_prices[td] = float(close)
        else:
            price_panel[code][td] = float(close)
    return dict(scores_by_date), dict(price_panel), index_prices


def main() -> None:
    with connection.session_scope() as session:
        scores_by_date, price_panel, index_prices = _load_data(session)

    if not scores_by_date:
        logger.warning("无历史评分数据，先运行 calculate_scores / backfill_history_scores")
        return

    rules = load_decision_rules().get("position_constraints", {})
    config = PortfolioConfig(
        max_weight=float(rules.get("single_stock_max", 0.25)),
    )
    result = run_portfolio_backtest(scores_by_date, price_panel, index_prices, config)
    sensitivity = parameter_sensitivity(scores_by_date, price_panel, index_prices)

    report_dir = Path(__file__).resolve().parents[1] / "docs" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    out = report_dir / "portfolio_backtest.md"

    lines = [
        "# 组合策略回测报告（Sprint 6.5/6.6）\n",
        f"生成日期：{date.today()}\n",
        "## 口径\n",
        "- 调仓信号日：历史月末评分日；执行价为信号日之后第一个可交易日收盘价（不使用信号当日收盘）。",
        "- 候选：综合评分 ≥ 入场阈值（默认 75）且风险等级非 HIGH/DATA_INVALID。",
        "- 权重：等权，单只上限 0.25，超出与未成交部分为现金；无候选则全现金。",
        "- 成本：换手 Σ|Δw| ×（佣金 0.03% + 印花税 0.05%/2）。\n",
        "## 汇总\n",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 组合累计收益 | {result.total_return:+.2%} |",
        f"| 基准（银行指数）累计收益 | {result.index_return:+.2%} |",
        f"| 超额收益 | {result.total_return - result.index_return:+.2%} |",
        f"| 最大回撤 | {result.max_drawdown:.2%} |",
        f"| 调仓期数 | {len(result.periods)} |",
        "\n## 参数稳定性（入场阈值）\n",
        "| 阈值 | 组合收益 | 基准收益 | 超额 | 最大回撤 | 期数 |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in sensitivity:
        lines.append(
            f"| {row['entry_threshold']:.0f} | {row['total_return']:+.2%} "
            f"| {row['index_return']:+.2%} | {row['excess']:+.2%} "
            f"| {row['max_drawdown']:.2%} | {row['n_periods']} |"
        )
    lines += ["\n## 分期明细\n", "| 信号日 | 持仓 | 现金 | 净收益 | 基准 | 净值 |", "|---|---:|---:|---:|---:|---:|"]
    for p in result.periods:
        lines.append(
            f"| {p['signal_date']} | {p['holdings']} | {p['cash_weight']:.0%} "
            f"| {p['net']:+.2%} | {p['index']:+.2%} | {p['equity']:.4f} |"
        )
    lines.append("\n> 样本期较短且为单边行情时结论有限；参数稳定性需样本外数据复核。\n")

    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"报告已写入 {out}")
    print(f"组合 {result.total_return:+.2%} / 基准 {result.index_return:+.2%} / 回撤 {result.max_drawdown:.2%}")


if __name__ == "__main__":
    main()
