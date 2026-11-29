"""回填历史评分：按月末序列对全部研究池银行重算评分。

用途：为评分分组收益验证（Sprint 6.4）生成历史评分序列。
幂等：已有同日同模型版本的评分自动跳过。

用法：python scripts/backfill_history_scores.py [--start 2024-08-01]
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import argparse  # noqa: E402
import calendar  # noqa: E402

from bank_thermometer.repositories import connection  # noqa: E402
from bank_thermometer.repositories.models import Valuation  # noqa: E402
from calculate_scores import score_all  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)


def month_ends(start: date, end: date) -> list[date]:
    """start~end 区间内的每月最后一个自然日。"""
    out = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        last_day = calendar.monthrange(y, m)[1]
        d = date(y, m, last_day)
        if start <= d <= end:
            out.append(d)
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=str, default="2024-08-01", help="回填起始日 YYYY-MM-DD")
    args = parser.parse_args()

    start = date.fromisoformat(args.start)
    today = date.today()

    # 数据起点：以估值表最早日期为准，避免在无数据月份空跑
    with connection.session_scope() as session:
        first = session.execute(
            __import__("sqlalchemy")
            .select(Valuation.trade_date)
            .order_by(Valuation.trade_date.asc())
            .limit(1)
        ).scalar_one_or_none()
    data_start = max(start, first) if first is not None else start
    # 首个评分日往后推1个月，保证有历史分位样本
    data_start = date(data_start.year, data_start.month, 1) + timedelta(days=32)
    data_start = date(data_start.year, data_start.month, 1)

    dates = month_ends(data_start, today)
    logger.info("回填历史评分：%d 个月末，%s ~ %s", len(dates), dates[0] if dates else "-", dates[-1] if dates else "-")
    for d in dates:
        scored = score_all(d)
        logger.info("%s 完成，%d 家评分", d, scored)


if __name__ == "__main__":
    main()
