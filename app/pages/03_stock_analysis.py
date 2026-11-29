"""页面：个股分析（建议面板 / 股息明细 / 五维子指标展开 / 估值 / 基本面）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pandas as pd
import streamlit as st

from bank_thermometer.config.loader import load_banks
from bank_thermometer.services.dividend_detail_service import get_dividend_detail
from bank_thermometer.services.indicator_detail_service import get_indicator_detail
from bank_thermometer.services.stock_service import get_stock_detail

st.title("📈 个股分析")

# 研究池下拉选择：显示“名称 代码”，默认南京银行
_banks = load_banks()["banks"]
_options = {f"{b['stock_name']}（{b['stock_code']}）": b["stock_code"] for b in _banks}
_default = next(
    (k for k, v in _options.items() if v == "601009"), next(iter(_options))
)
code = st.selectbox("选择银行", list(_options.keys()), index=list(_options).index(_default))
code = _options[code]
detail = get_stock_detail(code)

if detail is None:
    st.info("该股票暂无数据，请确认已采集并入库。")
    st.stop()

a, b, c = st.columns(3)
a.metric("最新收盘价", detail.get("close", "—"))
b.metric("PB", detail.get("pb", "—"))
c.metric("股息率(TTM)", detail.get("dividend_yield", "—"))

# ---------- 投资建议面板 ----------
sig = detail.get("signal")
if sig:
    st.subheader("💡 投资建议面板")
    m1, m2 = st.columns(2)
    m1.metric("建议动作", sig["建议动作"])
    m2.metric("综合评分", sig["总评分"])
    if sig["建议原因"]:
        st.write("**支持因素**")
        for reason in sig["建议原因"]:
            st.write(f"- {reason}")
    if sig["风险提示"]:
        st.write("**风险提示**")
        for risk in sig["风险提示"]:
            st.write(f"- {risk}")
    if sig["失效条件"]:
        st.caption("失效条件：" + "；".join(sig["失效条件"]))
    st.caption(f"建议日期：{sig['建议日期']} · 模型分析意见，不构成投资建议")

# ---------- 五维评分明细（可展开） ----------
st.subheader("🔍 五维评分明细")
ind = get_indicator_detail(code)
if not ind:
    st.info("暂无子指标明细，请先运行 `python scripts/calculate_scores.py`。")
else:
    st.caption(f"评分日期：{ind.get('_score_date')} · 点击维度展开子指标、原始值、来源与扣分原因")
    for dim_name, rows in ind.items():
        if dim_name.startswith("_"):
            continue
        total = sum(r["得分"] for r in rows if isinstance(r["得分"], (int, float)))
        full = sum(r["满分"] for r in rows)
        with st.expander(f"{dim_name}　—　{total:.1f} / {full:.0f} 分"):
            df = pd.DataFrame(rows).drop(columns=["代码"])
            st.dataframe(df, width="stretch", hide_index=True)

# ---------- 股息明细 ----------
st.subheader("💰 股息明细")
dv = get_dividend_detail(code)
if dv:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("最近12个月现金股息率", dv["ttm_yield"])
    c2.metric("最近年度现金分红率", dv["payout_ratio"])
    c3.metric("近5年分红稳定性", dv["continuity"])
    c4.metric("股息率-10年国债溢价", dv["premium"])
    st.write(f"最近年度每股分红：{dv['latest_dps']}　|　近5年实施分红的年度：{dv['impl_years']}　|　10年国债收益率：{dv['cn10y']}")
    if dv["pending"]:
        st.write("**已公告但尚未实施的分红**（预案/待实施，不计入 TTM）")
        st.dataframe(pd.DataFrame(dv["pending"]), width="stretch", hide_index=True)
    else:
        st.caption("当前无已公告未实施的分红方案。")
    st.write("**历年分红记录**")
    st.dataframe(pd.DataFrame(dv["history"]), width="stretch", hide_index=True)
else:
    st.info("暂无分红数据。")

# ---------- 估值 / 基本面 ----------
st.subheader("估值分析")
pb_fig = detail.get("pb_chart")
if pb_fig is not None:
    st.plotly_chart(pb_fig, width="stretch")

st.subheader("基本面与资产质量")
st.dataframe(detail.get("fundamentals"), width="stretch", hide_index=True)
st.caption("以上为模型分析意见，不构成投资建议。")
