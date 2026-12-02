"""按配置创建数据源；失败时不自动回退，避免重复触发东方财富限流。"""

import os

from bank_thermometer.collectors.akshare_adapter import AkshareAdapter
from bank_thermometer.collectors.tushare_adapter import TushareAdapter
from bank_thermometer.config.loader import load_data_sources
from bank_thermometer.config.settings import get_settings
from bank_thermometer.domain.exceptions import CollectorError


def create_adapter(data_type: str):
    get_settings()  # 加载项目 .env，不输出凭据
    config = load_data_sources()
    source = config["defaults"][data_type]
    if not config["sources"].get(source, {}).get("enabled", False):
        raise CollectorError(f"数据源未启用：{source}")
    if source == "tushare":
        return TushareAdapter(os.getenv("TUSHARE_TOKEN", ""))
    if source == "akshare":
        return AkshareAdapter()
    raise CollectorError(f"未知数据源：{source}")
