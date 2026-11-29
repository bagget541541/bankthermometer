"""Streamlit 主入口：银行股投资总览首页。

约束：本目录只做界面与交互，业务计算一律调用 services 层。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st

from bank_thermometer.services.dashboard_service import get_overview

st.set_page_config(page_title="银行股投资温度计", layout="wide")

st.title("🏦 A股银行股投资温度计")
st.caption("数据驱动的研究工具 · 模型分析意见不构成投资建议")

overview = get_overview()

col1, col2, col3, col4 = st.columns(4)
col1.metric("研究池银行数", overview["total_banks"])
col2.metric("高吸引力", overview["attractive_count"])
col3.metric("中性/观察", overview["neutral_count"])
col4.metric("风险预警", overview["risk_alert_count"])

st.divider()

if overview["latest_scores"]:
    st.subheader("综合评分排名")
    st.dataframe(
        overview["latest_scores"],
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("暂无评分数据。请先运行数据采集与评分任务：\n\n"
            "`python scripts/import_history.py` → `python scripts/calculate_scores.py`")
