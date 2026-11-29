# 最小 MVP 验证记录

日期：2026-11-29　|　环境：Windows / Python 3.11 / SQLite 回退 / AKShare 1.20.70

## 验证范围

按"数据 → 评分 → 应用"最小闭环验证，不依赖 PostgreSQL 安装。

| 步骤 | 命令 | 结果 |
|---|---|---|
| 建表+研究池 | `DB_URL=sqlite:///dev.db python scripts/init_db.py` | 11 张表创建，10 家银行写入 |
| 历史数据导入 | `python scripts/import_history.py` | 4 家试点银行：行情各 1211 条，估值 601~755 条 |
| 评分计算 | `python scripts/calculate_scores.py` | 4 家全部评分并生成建议 |
| 应用冒烟 | `streamlit run app/main.py` | HTTP 200 正常渲染 |

## 评分结果（模型版本 1.0.0）

| 银行 | PB分位 | 估值得分 | 综合评分 | 建议 |
|---|---:|---:|---:|---|
| 招商银行 | 低 | 17.15 | 17.15 | HOLD |
| 兴业银行 | 0.43 | 14.24 | 14.24 | HOLD |
| 宁波银行 | 0.53 | 11.67 | 11.67 | HOLD |
| 江苏银行 | 0.98 | 0.62 | 0.62 | HOLD |

全部触发 WATCH 风险否决（经营指标未入库，完整度不足），符合预期降级逻辑。

## 已知降级与限制

1. **股息维度为空**：百度估值接口"股息率"指标不可用，估值表 dividend_yield 为空列。
   后续从分红历史（dividend_history）自建滚动股息率。
2. **MVP 仅估值维度**：基本面/资产质量/市场周期需银行经营指标与宏观数据入库后启用。
3. **估值接口来源**：stock_zh_valuation_baidu（百度），口径需与定期报告核验；
   AKShare 已更名 stock_zh_a_hist_em（行情）适配器已同步更新。
4. **风险等级 WATCH**：核心经营指标缺失触发数据风险，建议降为 HOLD——
   正是"缺失数据不得输出积极建议"的设计行为。

## 需要用户配合的事项

- 如需 PostgreSQL 完整部署：`docker compose up -d db` 后按 README 完整部署章节执行。
- 如有 Tushare Token：填入 `.env` 可启用补充数据源（财务/分红更完整）。
- GitHub 推送：当前网络访问 GitHub 连接被重置，本地 8 个提交待推送，
  网络恢复后 `git push -u origin main`。
