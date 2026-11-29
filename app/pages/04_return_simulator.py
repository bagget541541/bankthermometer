"""页面：收益模拟器（三情景收益测算，见需求第五章）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st

from bank_thermometer.simulator.scenario_engine import run_scenarios

st.title("💹 收益模拟器")
st.caption("情景分析，不是价格预测。")

col1, col2 = st.columns(2)
buy_price = col1.number_input("买入价格（元）", min_value=0.01, value=10.0)
holding_months = col2.selectbox("持有期限（月）", [3, 6, 9, 12], index=3)

col3, col4 = st.columns(2)
future_bvps = col3.number_input("未来每股净资产 BVPS（元）", min_value=0.0, value=15.0)
target_pb = col4.number_input("目标 PB", min_value=0.0, value=0.6)

dividend = st.number_input("持有期预计每股分红（元）", min_value=0.0, value=0.4)

if st.button("计算三种情景"):
    result = run_scenarios(
        buy_price=buy_price,
        holding_months=holding_months,
        future_bvps=future_bvps,
        target_pb=target_pb,
        dividend_per_share=dividend,
    )
    st.dataframe(result, use_container_width=True, hide_index=True)
    st.caption("总收益率 =（目标价 − 买入价 + 分红）/ 买入价；年化按持有期折算。")
