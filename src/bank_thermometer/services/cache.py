"""Streamlit 缓存支持（审查待办 §6.8）：services 读函数经 st.cache_data 包装。

src 层不强依赖 Streamlit：未安装或非 Streamlit 环境（脚本/单测）时，
cache_data 退化为直调装饰器，行为与未加缓存一致。
TTL 300 秒：页面数据允许 5 分钟陈旧，与每日更新节奏匹配；
"每日更新"完成后可运行 `streamlit cache clear` 或等待 TTL 自然过期。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")

CACHE_TTL_SECONDS = 300

try:  # 仅 Streamlit 运行时启用真实缓存
    import streamlit as st

    def cache_data(fn: Callable[..., T]) -> Callable[..., T]:
        return st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)(fn)

except ImportError:  # 脚本 / 单测环境：无 Streamlit，退化为直调

    def cache_data(fn: Callable[..., T]) -> Callable[..., T]:
        return fn
