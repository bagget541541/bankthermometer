"""业务异常定义。"""


class CollectorError(Exception):
    """数据采集失败（网络、接口变化、空数据等）。"""


class DataValidationError(Exception):
    """数据校验不通过。"""


class InsufficientDataError(Exception):
    """关键指标缺失或完整度不足，无法输出正式评分。"""
