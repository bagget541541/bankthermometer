"""页面：银行股温度计（五维评分横向比较）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st

from bank_thermometer.services.score_service import get_thermometer_table

st.title("🌡️ 银行股温度计")

df = get_thermometer_table()
if df.empty:
    st.info("暂无评分数据，请先运行 `python scripts/calculate_scores.py`。")
    st.stop()

col1, col2, col3 = st.columns(3)
sort_by = col1.selectbox("排序字段", ["综合评分", "估值评分", "股息评分", "基本面评分", "资产质量评分"], index=0)
ascending = col2.checkbox("升序", value=False)
min_score = col3.slider("最低综合评分", 0, 100, 0)

action_filter = st.selectbox(
    "按投资建议筛选",
    ["全部", "考虑增持", "初步建仓", "持有", "观察", "减持评估", "退出评估", "暂不形成建议"],
    index=0,
)
df = df[df["综合评分"] >= min_score]
if action_filter != "全部":
    df = df[df["投资建议"] == action_filter]

st.dataframe(df.sort_values(sort_by, ascending=ascending),
             use_container_width=True, hide_index=True)
st.caption("综合评分 0~100；区间阈值为第一版待回测验证参数。模型分析意见不构成投资建议。")
