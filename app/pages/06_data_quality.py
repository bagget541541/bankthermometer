"""页面：数据质量监控与模型配置。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st

from bank_thermometer.config.loader import load_indicators, load_scoring
from bank_thermometer.services.data_quality_service import get_quality_summary

st.title("🧭 数据质量与模型配置")

summary = get_quality_summary()
st.subheader("数据更新状态")
st.dataframe(summary, use_container_width=True, hide_index=True)

st.subheader("当前模型配置")
st.write("模型版本：", load_scoring().get("model_version"))
st.write("五维权重：", load_scoring().get("total_weights"))
st.write("评分阈值：", load_scoring().get("thresholds"))
st.write("指标定义：", load_indicators().get("dimensions"))
st.caption("配置变更必须产生新模型版本，不覆盖已用于历史回测的参数。")
