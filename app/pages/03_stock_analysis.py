"""页面：个股分析（估值/股息/基本面/风险五区域）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st

from bank_thermometer.services.stock_service import get_stock_detail

st.title("📈 个股分析")

code = st.text_input("股票代码（六位）", value="600036", max_chars=6)
detail = get_stock_detail(code)

if detail is None:
    st.info("该股票暂无数据，请确认已采集并入库。")
    st.stop()

a, b, c = st.columns(3)
a.metric("最新收盘价", detail.get("close", "—"))
b.metric("PB", detail.get("pb", "—"))
c.metric("股息率", detail.get("dividend_yield", "—"))

st.subheader("估值分析")
pb_fig = detail.get("pb_chart")
if pb_fig is not None:
    st.plotly_chart(pb_fig, use_container_width=True)
st.write("PB历史分位：", detail.get("pb_percentile", "—"))

st.subheader("股息分析")
st.write("历年每股现金分红：", detail.get("dividends", "—"))

st.subheader("基本面与风险")
st.dataframe(detail.get("fundamentals"), use_container_width=True, hide_index=True)
st.caption("以上为模型分析意见，不构成投资建议。")
