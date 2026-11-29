"""配置加载器：统一读取 configs/*.yaml，业务参数与代码分离。"""

from functools import lru_cache
from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parents[3] / "configs"


def _load_yaml(name: str) -> dict:
    path = CONFIG_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {path}")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=None)
def load_banks() -> dict:
    return _load_yaml("banks.yaml")


@lru_cache(maxsize=None)
def load_indicators() -> dict:
    return _load_yaml("indicators.yaml")


@lru_cache(maxsize=None)
def load_scoring() -> dict:
    return _load_yaml("scoring.yaml")


@lru_cache(maxsize=None)
def load_decision_rules() -> dict:
    return _load_yaml("decision_rules.yaml")


@lru_cache(maxsize=None)
def load_data_sources() -> dict:
    return _load_yaml("data_sources.yaml")


def model_version() -> str:
    """当前评分模型版本。配置变更必须提升版本号，禁止覆盖历史回测所用版本。"""
    return str(load_scoring().get("model_version", "unknown"))
