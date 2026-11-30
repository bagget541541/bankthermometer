"""股息明细服务：TTM股息率 / 年度分红率 / 分红稳定性 / 风险溢价 / 未实施预案 / 历年记录。

口径：
- TTM 股息率：近12个月**已实施**每股现金分红 / 最新收盘价（含中期分红，按除权除息日归属）
- 最近年度现金分红率 = 最近年度每股现金分红 / 最新收盘价（年度口径，非滚动）
- 已公告未实施：状态非"实施"的预案，不计入 TTM
"""

from datetime import date, timedelta

from sqlalchemy import select

from bank_thermometer.services.cache import cache_data
from bank_thermometer.repositories import connection
from bank_thermometer.repositories.models import DailyPrice, DividendHistory, MacroIndicators
from bank_thermometer.utils.logger import get_logger

logger = get_logger(__name__)

IMPLEMENTED = "实施"


def _is_implemented(status: str | None) -> bool:
    return bool(status) and IMPLEMENTED in status


@cache_data
def get_dividend_detail(stock_code: str, as_of: date | None = None) -> dict | None:
    as_of = as_of or date.today()
    try:
        with connection.session_scope() as session:
            rows = session.execute(
                select(DividendHistory)
                .where(DividendHistory.stock_code == stock_code)
                .order_by(DividendHistory.fiscal_year.desc(), DividendHistory.id.desc())
            ).scalars().all()
            price_row = session.execute(
                select(DailyPrice.close_price)
                .where(
                    DailyPrice.stock_code == stock_code,
                    DailyPrice.trade_date <= as_of,
                    DailyPrice.close_price.isnot(None),
                )
                .order_by(DailyPrice.trade_date.desc())
                .limit(1)
            ).scalar_one_or_none()
            cn10y_row = session.execute(
                select(MacroIndicators.indicator_value)
                .where(
                    MacroIndicators.indicator_code == "CN10Y_YIELD",
                    MacroIndicators.observation_date <= as_of,
                )
                .order_by(MacroIndicators.observation_date.desc())
                .limit(1)
            ).scalar_one_or_none()

        if not rows:
            return None
        price = float(price_row) if price_row else None
        cn10y = float(cn10y_row) if cn10y_row is not None else None

        implemented = [
            r for r in rows
            if _is_implemented(r.dividend_status) and r.ex_dividend_date is not None
            and r.dividend_per_share is not None and r.ex_dividend_date <= as_of
        ]
        pending = [
            r for r in rows
            if not _is_implemented(r.dividend_status) and r.dividend_per_share is not None
        ]

        # TTM：近12个月已实施
        ttm_dps = sum(
            float(r.dividend_per_share) for r in implemented
            if as_of - timedelta(days=365) <= r.ex_dividend_date <= as_of
        )
        ttm_yield = (ttm_dps / price) if price else None

        # 最近年度：取已实施记录中最新 fiscal_year 的年度合计（年报+中期）
        latest_year = max(int(r.fiscal_year) for r in implemented) if implemented else None
        latest_dps = (
            sum(float(r.dividend_per_share) for r in implemented if int(r.fiscal_year) == latest_year)
            if latest_year is not None else 0.0
        )
        payout = (latest_dps / price) if price and latest_dps else None

        # 近5年稳定性：窗口内实施分红的年份数 / 覆盖年数
        # 覆盖年数 = min(5, as_of 年 - 首条分红记录年份 + 1)，上市不足 5 年不被系统性低估（审查 #19）
        win_start = as_of - timedelta(days=365 * 5)
        impl_years = sorted({
            int(r.fiscal_year) for r in implemented
            if win_start <= r.ex_dividend_date <= as_of
        })
        if impl_years:
            first_record_year = min(int(r.fiscal_year) for r in rows)
            coverage = min(5, max(as_of.year - first_record_year + 1, 1))
            continuity = len(impl_years) / coverage
        else:
            continuity = None

        premium = (ttm_yield - cn10y) if ttm_yield is not None and cn10y is not None else None

        history = [
            {
                "年度": int(r.fiscal_year),
                "每股现金分红": float(r.dividend_per_share) if r.dividend_per_share is not None else None,
                "除权除息日": r.ex_dividend_date,
                "状态": r.dividend_status,
            }
            for r in rows
        ]
        pending_rows = [
            {
                "年度": int(r.fiscal_year),
                "每股现金分红": float(r.dividend_per_share),
                "状态": r.dividend_status,
                "股权登记日": r.record_date,
            }
            for r in pending
        ]

        return {
            "ttm_yield": f"{ttm_yield:.2%}" if ttm_yield is not None else "—",
            "payout_ratio": f"{payout:.2%}" if payout is not None else "—",
            "continuity": f"{continuity:.0%}" if continuity is not None else "—",
            "premium": f"{premium:+.2%}" if premium is not None else "—",
            "latest_dps": f"{latest_dps:.3f} 元（{latest_year} 年度）" if latest_year else "—",
            "impl_years": "、".join(str(y) for y in impl_years) if impl_years else "—",
            "cn10y": f"{cn10y:.2%}" if cn10y is not None else "—",
            "pending": pending_rows,
            "history": history,
        }
    except Exception as e:
        logger.warning("股息明细不可用 %s：%s", stock_code, e)
        return None
