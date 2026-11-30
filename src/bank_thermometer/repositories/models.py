"""SQLAlchemy 模型：核心11表（见工程设计文档第5章）。

口径约定：
- 比例字段用小数存储（0.0125 = 1.25%）。
- 金额统一人民币元。
- announcement_date / data_available_date 用于防止未来数据泄漏。
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class BankUniverse(Base):
    __tablename__ = "bank_universe"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10), unique=True)
    stock_name: Mapped[str] = mapped_column(String(50))
    bank_type: Mapped[str] = mapped_column(String(30))
    listing_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class DailyPrice(Base):
    __tablename__ = "daily_price"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    trade_date: Mapped[datetime] = mapped_column(Date)
    open_price: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    high_price: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    low_price: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    close_price: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    volume: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    amount: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    adj_factor: Mapped[float | None] = mapped_column(Numeric(18, 8), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (
        UniqueConstraint("stock_code", "trade_date", name="uq_daily_price"),
        Index("idx_daily_price_date", "trade_date"),
    )


class Valuation(Base):
    __tablename__ = "valuation"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    trade_date: Mapped[datetime] = mapped_column(Date)
    pb: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    pe: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    market_cap: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    bvps: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    dividend_yield: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("stock_code", "trade_date", name="uq_valuation"),)


class FinancialReport(Base):
    __tablename__ = "financial_report"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    report_period: Mapped[datetime] = mapped_column(Date)
    announcement_date: Mapped[datetime] = mapped_column(Date)
    data_available_date: Mapped[datetime] = mapped_column(Date)
    revenue: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    net_profit: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    net_profit_parent: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    roe: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    eps: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    bvps: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    total_assets: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    total_equity: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    data_version: Mapped[int] = mapped_column(Integer, default=1)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (
        UniqueConstraint("stock_code", "report_period", "data_version", name="uq_financial_report"),
        Index("idx_financial_available", "stock_code", "data_available_date"),
    )


class BankIndicators(Base):
    __tablename__ = "bank_indicators"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    report_period: Mapped[datetime] = mapped_column(Date)
    announcement_date: Mapped[datetime] = mapped_column(Date)
    data_available_date: Mapped[datetime] = mapped_column(Date)
    nim: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    npl_ratio: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    special_mention_ratio: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    provision_coverage: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    loan_provision_ratio: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    capital_adequacy_ratio: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    tier1_capital_ratio: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    core_tier1_ratio: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("stock_code", "report_period", name="uq_bank_indicators"),)


class DividendHistory(Base):
    __tablename__ = "dividend_history"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    fiscal_year: Mapped[int] = mapped_column(Integer)
    dividend_per_share: Mapped[float | None] = mapped_column(Numeric(18, 6), nullable=True)
    dividend_total: Mapped[float | None] = mapped_column(Numeric(24, 4), nullable=True)
    proposal_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    approval_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    record_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    ex_dividend_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    payment_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    dividend_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    # 业务键唯一约束：同一股票同一除权除息日只能有一笔分红。
    # 不能用 (fiscal_year, status)：同一年度可有多笔独立分红（年报+中期，除息日不同）。
    __table_args__ = (
        UniqueConstraint("stock_code", "ex_dividend_date", name="uq_dividend_history"),
        Index("idx_dividend_stock_year", "stock_code", "fiscal_year"),
    )


class MacroIndicators(Base):
    __tablename__ = "macro_indicators"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    indicator_code: Mapped[str] = mapped_column(String(50))
    observation_date: Mapped[datetime] = mapped_column(Date)
    release_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    data_available_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    indicator_value: Mapped[float | None] = mapped_column(Numeric(24, 8), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("indicator_code", "observation_date", name="uq_macro"),)


class IndicatorResults(Base):
    __tablename__ = "indicator_results"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    indicator_code: Mapped[str] = mapped_column(String(50))
    observation_date: Mapped[datetime] = mapped_column(Date)
    raw_value: Mapped[float | None] = mapped_column(Numeric(24, 8), nullable=True)
    normalized_value: Mapped[float | None] = mapped_column(Numeric(18, 8), nullable=True)
    score: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    weight: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    data_quality: Mapped[str | None] = mapped_column(String(30), nullable=True)
    model_version: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    # 四元业务键唯一约束，重算评分不累积重复行（审查 #11）
    __table_args__ = (
        UniqueConstraint(
            "stock_code", "indicator_code", "observation_date", "model_version",
            name="uq_indicator_results",
        ),
        Index("idx_indicator_results", "stock_code", "observation_date"),
    )


class BankScore(Base):
    __tablename__ = "bank_score"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    score_date: Mapped[datetime] = mapped_column(Date)
    valuation_score: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    dividend_score: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    fundamental_score: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    asset_quality_score: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    market_cycle_score: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    total_score: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    data_completeness: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    model_version: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (
        UniqueConstraint("stock_code", "score_date", "model_version", name="uq_bank_score"),
    )


class InvestmentSignal(Base):
    __tablename__ = "investment_signal"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    stock_code: Mapped[str] = mapped_column(String(10))
    signal_date: Mapped[datetime] = mapped_column(Date)
    total_score: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    investment_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    recommended_action: Mapped[str | None] = mapped_column(String(50), nullable=True)
    suggested_position_min: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    suggested_position_max: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    reasons: Mapped[list | None] = mapped_column(JSON, nullable=True)
    risks: Mapped[list | None] = mapped_column(JSON, nullable=True)
    invalidation_conditions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    # 业务键唯一约束：重跑评分流水线不累积重复信号行（补审 #39）
    __table_args__ = (
        UniqueConstraint("stock_code", "signal_date", "model_version", name="uq_investment_signal"),
    )


class ModelConfig(Base):
    __tablename__ = "model_config"
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    model_version: Mapped[str] = mapped_column(String(30))
    config_type: Mapped[str] = mapped_column(String(50))
    config_json: Mapped[dict] = mapped_column(JSON)
    effective_date: Mapped[datetime] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("model_version", "config_type", name="uq_model_config"),)
