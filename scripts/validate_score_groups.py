"""评分分组收益验证（Sprint 6.4）：检验评分是否有区分度。

读取 bank_score 历史评分 + daily_price 价格，按评分区间统计未来 3/6/9/12 个月
平均收益，输出 Markdown 报告到 docs/reports/。

用法：python scripts/validate_score_groups.py
"""

import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import select  # noqa: E402

from bank_thermometer.backtest.engine import score_group_returns  # noqa: E402
from bank_thermometer.repositories import connection  # noqa: E402
from bank_thermometer.repositories.models import BankScore, DailyPrice  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)

BANDS = [(0, 60), (60, 75), (75, 101)]  # 与评分状态阈值对齐（WEAK/NEUTRAL+ATTRACTIVE/HIGH）


def build_price_panel(session) -> dict[str, "list[tuple]"]:
    """stock_code → [(trade_date, close)]，剔除指数伪代码。"""
    panel = defaultdict(list)
    rows = session.execute(
        select(DailyPrice.stock_code, DailyPrice.trade_date, DailyPrice.close_price)
        .where(DailyPrice.close_price.isnot(None))
        .order_by(DailyPrice.trade_date.asc())
    ).all()
    for code, td, close in rows:
        if code == "399986":  # 银行指数，非个股
            continue
        panel[code].append((td, float(close)))
    return dict(panel)


def main() -> None:
    with connection.session_scope() as session:
        scores = session.execute(
            select(BankScore.stock_code, BankScore.score_date, BankScore.total_score)
            .where(BankScore.total_score.isnot(None))
            .order_by(BankScore.score_date.asc())
        ).all()
        panel_raw = build_price_panel(session)

    # 转为按日的价格序列（ScoreGroupReturns 需要 Series-like）
    price_panel = {}
    for code, pts in panel_raw.items():
        dates = [d for d, _ in pts]
        prices = [p for _, p in pts]
        price_panel[code] = dict(zip(dates, prices))

    scores_by_date = defaultdict(list)
    for code, sd, total in scores:
        scores_by_date[sd].append((code, float(total)))

    # 复用 backtest 分组逻辑：price_panel 值为 dict，engine 以 [] 取值——转换为可索引结构
    class _Series(dict):
        def loc(self, d):
            return type("S", (), {})()

    class _Wrap:
        def __init__(self, mapping):
            self.mapping = dict(mapping)

        def __getitem__(self, k):
            return self.mapping[k]

    class _Wrapper:
        """支持 loc[:date] 与 loc[date:target] 切片语义的最小实现。"""

        def __init__(self, items):
            items = sorted(items)
            self.dates = [d for d, _ in items]
            self.prices = [p for _, p in items]

        class _Loc:
            def __init__(self, wrapper):
                self._w = wrapper

            def __getitem__(self, key):
                if isinstance(key, slice):
                    lo = key.start
                    hi = key.stop
                    out = [
                        (d, p)
                        for d, p in zip(self._w.dates, self._w.prices)
                        if (lo is None or d >= lo) and (hi is None or d <= hi)
                    ]
                    return _Sliced([p for _, p in out], [d for d, _ in out])
                return None

        class _Iloc:
            def __init__(self, wrapper):
                self._w = wrapper

            def __getitem__(self, idx):
                return self._w.prices[idx]

        @property
        def loc(self):
            return self._Loc(self)

        @property
        def iloc(self):
            return self._Iloc(self)

        def __len__(self):
            return len(self.dates)

        @property
        def empty(self):
            return len(self.dates) == 0

    class _Sliced:
        def __init__(self, prices, dates):
            self.prices = prices
            self.index = dates

        def __len__(self):
            return len(self.prices)

        @property
        def empty(self):
            return len(self.prices) == 0

        def __getitem__(self, idx):
            return self.prices[idx]

        @property
        def iloc(self):
            return self

    panel = {code: _Wrap(pts) for code, pts in panel_raw.items()}

    # score_group_returns 内部调用 future_returns(prices, ...)，其 loc 语义由 _Wrapper 提供
    price_panel_wrapped = {code: _Wrapper(pts) for code, pts in panel_raw.items()}

    df = score_group_returns(scores_by_date, price_panel_wrapped)
    print(df.to_string())

    report_dir = Path(__file__).resolve().parents[1] / "docs" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    out = report_dir / "score_group_returns.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write("# 评分分组未来收益验证\n\n")
        f.write("生成日期：{}\n\n".format(date.today()))
        f.write("评分区间：0-60（低）/ 60-75（中）/ 75-101（高），按月末历史评分统计。\n\n")
        f.write(df.to_markdown())
        f.write("\n\n> 样本期内为单边行情时区分度有限；结论需结合样本外数据复核。\n")
    print(f"报告已写入 {out}")


if __name__ == "__main__":
    main()
