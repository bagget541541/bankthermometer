"""业务枚举：与数据库及配置保持统一口径。"""

from enum import Enum


class BankType(str, Enum):
    JOINT_STOCK = "JOINT_STOCK"
    CITY_COMMERCIAL = "CITY_COMMERCIAL"
    RURAL_COMMERCIAL = "RURAL_COMMERCIAL"


class RiskLevel(str, Enum):
    NORMAL = "NORMAL"
    WATCH = "WATCH"
    HIGH = "HIGH"
    DATA_INVALID = "DATA_INVALID"


class InvestmentAction(str, Enum):
    WATCH = "WATCH"
    INITIAL_BUILD = "INITIAL_BUILD"
    ADD_POSITION = "ADD_POSITION"
    HOLD = "HOLD"
    REDUCE = "REDUCE"
    EXIT_REVIEW = "EXIT_REVIEW"
    NO_RECOMMENDATION = "NO_RECOMMENDATION"


class Dimension(str, Enum):
    VALUATION = "valuation"
    DIVIDEND = "dividend"
    FUNDAMENTAL = "fundamental"
    ASSET_QUALITY = "asset_quality"
    MARKET_CYCLE = "market_cycle"


class DataQuality(str, Enum):
    VALID = "VALID"
    INCOMPLETE = "INCOMPLETE"
    INVALID = "INVALID"
