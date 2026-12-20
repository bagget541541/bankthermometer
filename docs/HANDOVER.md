# 项目交接文档（Handover）

最后更新：2026-12-20（评分系统估值占比重构与决策引擎联动优化，模型升级至 1.2.0） ｜ 当前版本：v0.2.0 ｜ 模型版本：1.2.0

### 2026-12-20 核心模型重构记录（解决估值占比过高与优质行逆向淘汰）

1. **现状问题诊断**：原模型 `1.0.0` 估值名义占 25 分，由 `PB_PERCENTILE_5Y` 单指标独占并采用直接线性映射，单因子极差高达 24 分；且与股息率被动推高产生“双重计价”（复合影响达近 40%），导致绩优银行（如江苏银行、宁波银行）因 PB 处于历史相对高位被严重误伤扣分甚至建议减仓，诱发“逆向淘汰”和“价值陷阱”。
2. **阶段一（Commit `0b4796f`）**：
   - 估值总权重由 25 分降至 15 分，释放的 10 分加权至资产质量（20→25分）与基本面质量（25→28分），市场周期微调至 12 分。
   - `PB_PERCENTILE_5Y` 废除直接线性扣分，改用连续分段线性插值（常态 25%~75% 分位维持在 50~75 分中枢），模型版本升至 `1.1.0`。
3. **阶段二（Commit `fbb7844`）**：
   - 估值维度多指标化：PB五年分位（8分）+ 同业可比PB分位（4分）+ PB-ROE估值安全边际（3分）。
   - 引入基于 Gordon 模型与必要回报率 $COE=10\%$ 的 PB-ROE 折溢价指标（$\text{安全边际} = \frac{\text{理论PB}-\text{实际PB}}{\text{理论PB}}$），使高 ROE 支撑下的高估值获得安全边际补偿，模型版本升至 `1.2.0`。
4. **阶段三（Commit `b7441b5`）**：
   - 完成 2024-09 至 2026-11 历史 27 个月末评分全量重算入库。
   - 回测对比验证：在 70 分积极关注门槛下，组合累计收益由原模型 `1.0.0` 的 **+4.89%** 大幅提升至新模型 `1.2.0` 的 **+11.41%**（75分门槛下由 +1.11% 提升至 +7.31%）。
   - 决策引擎深化：增加规则 C 增强联动——资产质量与基本面优异（质量分 $\ge 38$）的标的若因估值项使得总分落在 45~60 分的 WATCH 区间，系统启动估值容忍机制，自动调优建议动作至 `HOLD`（持有观察/逢调整关注），不再给出弱势减仓建议。

---

### 2026-12-02 数据源调整（历史记录）

1. 当前账户 120 积分：每日及单股票更新行情使用 Tushare `daily`，不请求 `daily_basic`、`adj_factor` 或分红接口；不自动回退东方财富。官方标准权限：`daily` 最低 120 积分、50 次/分钟；`daily_basic` 与 `adj_factor` 至少 2000 积分。此前免费账户补充接口实测记录不代表通用权限。
2. `configs/data_sources.yaml` 已启用 Tushare，`daily_price: tushare`、`valuation: akshare`。`.env` 需配置 `TUSHARE_TOKEN`，适配器直接传入 Token，不写用户目录 `tk.csv`；项目依赖已包含 tushare。
3. Tushare 不复权收盘价直接入库；`vol` 映射 `volume`（与原 AKShare 一致，单位为手），`amount` 千元乘 1000 转元；复权因子缺失保留空值，不伪造。
4. `scripts/update_daily.py` 实际执行最近 7 天行情、百度 PB 增量、自建股息率回填；不新增财务或分红采集。股息率依赖库内已有已实施分红明细，仍需定期单独维护分红数据。行情与估值独立执行，任一任务异常返回退出码 1，bat 停止后续评分，避免报假成功。`scripts/update_single.py` 只更新行情。
5. 入库按股票代码和交易日期幂等，保留已有记录；百度 PB 与原数据交叉使用前应关注口径一致性。本次未更改模型规则或权重。官方权限文档：https://tushare.pro/document/1?doc_id=290 。

---

## 1. 项目是什么

A股银行股投资温度计：自动采集 10 家银行的市场/财务/经营数据，按五维评分（估值 25 + 股息 20 + 基本面 25 + 资产质量 20 + 市场周期 10，满分 100）计算投资温度，经独立风险引擎否决后生成分级投资建议，并支持收益模拟与历史回测验证。

**定位**：研究辅助工具，模型输出建议但不自动交易；所有建议必须可追溯、可复现。

## 2. 当前状态（截至交接日）

### 已完成并验证

| 模块 | 状态 | 说明 |
|---|---|---|
| 工程骨架 |完成| src/bank_thermometer 模块化单体，configs 与代码分离 |
| 数据库 | 完成 | SQLAlchemy 11 张核心表；支持 PostgreSQL（生产）与 SQLite（开发/演示，DB_URL 覆盖） |
| 数据采集 | 完成 | AKShare（主）+ Tushare（补充）；幂等入库、3 次递增重试、失败不覆盖有效数据 |
| 指标引擎 | 完成 | 五维指标全部支持 as_of_date 防未来数据泄漏 |
| 评分/风险/决策 | 完成 | 100 分制五维 15 项子指标、四级风险否决、建议带原因与失效条件、仓位区间；子指标明细落库 indicator_results |
| Streamlit 应用 | 完成 | 6 个页面：总览/温度计/个股（含五维明细展开+股息明细）/模拟器/回测占位/数据质量 |
| 回测 | 已完成 | 评分分组收益统计（6.4）；组合策略回测：月度调仓/执行价/成本/基准比较/阈值参数稳定性（6.5/6.6），报告见 `docs/reports/portfolio_backtest.md` |
| 测试 | 51 项单元测试全部通过 | 含关键验收测试（可复现性、防泄漏、风险否决、比例口径、组合回测、同业PB分位、PB-ROE边际） |
| 代码审查 | 已完成一轮 | 36 项发现，三轮修复 25 项；详见 `docs/CODE_REVIEW.md`（含未审查文件清单） |
| 模型优化迭代 | 已完成三阶段落地 | 估值权重降至15、非线性平滑、同业PB/ROE边际联动、决策引擎质量容忍；详见 `docs/reports/valuation_weight_optimization_plan.md` |

### 评分体系（模型版本 1.2.0，权重以 `configs/indicators.yaml` 为准，配置驱动）

| 维度 | 满分 | 子指标与权重分配 |
|---|---:|---|
| 估值吸引力 | 15 | PB五年历史分位(8) / 同业可比PB分位(4) / PB-ROE估值安全边际(3) |
| 股息吸引力 | 20 | TTM股息率(8) / 股息率五年分位(5) / 近5年分红稳定性(3) / 相对10年国债溢价(2) |
| 基本面质量 | 28 | 盈利质量 ROE(17) / 经营增长 归母净利润同比(11) |
| 资产质量 | 25 | 不良率(8) / 拨备覆盖率(7) / 贷款拨备率(4) / 资本充足率(6) |
| 市场与周期 | 12 | 板块20日趋势(4) / 个股相对强弱(4) / 国债收益率变化(2) / 成交情绪(2) |

**TTM 股息率口径（评分与明细页统一）**：近 12 个月**已实施**每股现金分红 ÷ as_of 前最新收盘价；含中期分红，按除权除息日归属；未实施预案不计入。实现在 `calculate_scores.py` 与 `dividend_detail_service.py` 两处同口径。

### 数据现状（SQLite dev.db，10 家银行）

- 行情：约 1200+ 条/家（东方财富源，不复权 + 复权因子另存）
- 估值：PB/PE 历史约 600~800 条/家（百度源；股息率列由分红自建回填，**仅作历史分位参考，评分 TTM 以分红明细实时计算为准**）
- 财务指标：ROE/每股净资产/EPS/净利润，27 期/家（新浪源，**公告日期为保守估计：季报/半年报"报告期+90天"，年报"+120天"**）
- 银行经营指标：不良率/贷款总额/不良余额/资本充足率/净息差，55~120 期/家（东财 F10 源，**NOTICE_DATE 为真实公告日期**）
- 拨备覆盖率 = 贷款拨备率 × 贷款总额 / 不良余额（**注意：东财 LOAN_ADVANCES 是贷款和垫款总额，不是损失准备，不可直接用**）
- 分红历史：每股分红/除权除息日/实施进度（东财源，含中期分红，188 条）；**业务键为 stock_code+ex_dividend_date**（同年度可有多笔独立分红，不可用年度+状态做唯一键）
- 银行指数（399986）日线 1673 条、10 年期国债收益率 1722 条
- 历史评分：2024-09 至 2026-11 共 27 个月末 × 10 家（全量支持模型 1.2.0）；子指标明细 indicator_results 与评分同步落库

## 3. 如何运行

```powershell
# 日常使用（Windows 双击）
启动应用.bat      # Streamlit → http://localhost:8501
每日更新.bat      # ①行情估值增量 → ②当日评分 → ③历史月末评分回填（幂等）
单股票更新.bat    # 限流恢复后先验证一只（默认 600036，可传参或输入代码）；只试 1 次不自动重试

# 命令行等价（PowerShell 需先 $env:DB_URL="sqlite:///dev.db"）
python scripts/update_single.py 000001   # 单只股票增量更新（可加第二参数指定回看天数，默认 7）
python scripts/init_db.py              # 建表 + 研究池（10家）
python scripts/import_history.py       # 历史行情/估值/财务/分红全量导入
python scripts/update_daily.py         # 每日增量行情
python scripts/calculate_scores.py     # 当日评分（--as-of 支持历史日期）
python scripts/backfill_history_scores.py   # 月末历史评分回填
python scripts/validate_score_groups.py     # 评分分组收益验证 → docs/reports/
python -m pytest tests/unit -q         # 单元测试（当前 45 项）
```

环境变量（.env，已在 gitignore 中）：`DB_URL`（优先）或 `DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD`；`TUSHARE_TOKEN`（当前 120 积分用于 daily 日行情，见文首数据源调整）。

## 4. 必须遵守的工程约束（改代码前先读）

1. **防未来数据泄漏**：所有历史计算必须走 `data_available_date <= as_of` 过滤；财务/经营指标的真实公告日期来自东财接口 `NOTICE_DATE`；新浪财务接口无公告日期，按报告期类型保守估计（季报/半年报 +90 天，**年报 +120 天**，因年报法定截止为次年 4/30）。取"最近 N 条"数据时必须 `desc + limit 再 reverse`，直接 `asc + limit` 会取到最旧数据。
2. **参数配置化**：评分权重、阈值、风控规则全在 `configs/*.yaml`，代码不硬编码。**修改参数必须提升 model_version**，禁止覆盖历史回测所用版本。
3. **口径统一**：比例字段一律小数存储（`percent_to_decimal(value, is_percent=True)`，口径由调用方按源列语义显式指定，**不按数值大小猜测**，负数同样处理）；金额一律人民币元；股票代码一律六位字符串。
4. **缺失即降级**：关键指标（NPL/拨备/ROE）缺失 → DATA_INVALID → 不输出积极建议；非关键缺失在维度内权重重归一化。
5. **页面不写业务逻辑**：app/ 只做展示，数据组装一律经 services 层；核心计算在 src/ 下。
6. **每日更新幂等**：唯一键去重（行情 stock_code+trade_date；财务 stock_code+report_period+data_version；**分红 stock_code+ex_dividend_date**；子指标明细 stock_code+indicator_code+observation_date+model_version），重复跑不产生脏数据。

## 5. 数据源实测结论（踩坑记录，重要）

| 接口 | 状态 | 说明 |
|---|---|---|
| `stock_zh_a_hist_em` | 可用 | 行情。原名 stock_zh_a_hist 已更名（1.20.46） |
| `index_zh_hist_em` | 可用 | 指数行情。原名 index_zh_a_hist 已更名（1.20.44） |
| `stock_zh_valuation_baidu` | 部分可用 | PB 可取；**“股息率”指标返回 NoneType 会报错**，故股息率改由分红明细自建 |
| `stock_fhps_detail_em` | 可用 | 分红明细。原名 stock_fhps_detail 已更名 |
| `stock_financial_analysis_indicator`（新浪） | 可用 | ROE/每股净资产/EPS/净利润，无公告日期 |
| `stock_financial_analysis_indicator_em`（东财，**symbol 需带 .SH/.SZ 后缀**） | 可用 | **银行监管指标全在这里**：NONPERLOAN/LOAN_ADVANCES/NON_PERFORMING_LOAN/LOAN_PROVISION_RATIO/NEWCAPITALADER/NET_INTEREST_MARGIN + NOTICE_DATE |
| Tushare `dividend`/`daily_basic` | 可用但限频 | 1 次/小时（dividend）、1 次/分钟（daily_basic）；适配器已做绕过代理与限频解耦 |
| Tushare `fina_indicator`/`income`/`balancesheet` | **无权限** | 免费档积分不足 |

**AKShare 已安装版本 1.20.70，接口频繁更名**——报“已更名”或“无属性”时先看报错提示的新接口名。

**东方财富 push2 行情限流（2026-11-30 实测）**：`stock_zh_a_hist_em` 底层是东财 push2 接口，短时间内请求过多会封 IP。首次限流约 5 分钟恢复，**反复触发后实测 1.5 小时以上仍未解除**（报错文本里的"40 分钟以上"是保守值）。等待期间继续请求会延长封禁。已做的防抖（`scripts/update_daily.py`）：① 股票之间固定间隔 10 秒（`REQUEST_INTERVAL_SECONDS`，仍频繁触发可调大到 20–30 秒）；② 行情重试退避从 5/15/45 秒改为 60/180/300 秒（`with_retry` 的 `backoff_seconds` 参数）。重度限流时不要反复重跑，静默数小时或换网络（出口 IP 被拉黑时手机热点可绕过）。

## 6. 待办与迭代方向（按优先级）

1. ~~评分系统估值过重优化（Sprint 7.3.1 ~ 7.3.3）~~ **已全部完成**（2026-12-20）：
   - 估值权重降至 15、非线性平滑、同业PB/ROE边际联动、决策引擎质量容忍；模型升级至 `1.2.0`。
   - 回测验证：入场门槛 70 时，收益由 +4.89% 翻倍至 +11.41%；75 门槛下由 +1.11% 增至 +7.31%。
2. **净息差（NIM）与核心一级资本充足率指标接入**：
   - 当前基本面质量与资产质量已有不良率、拨备、ROE 等；可进一步将库内已有的净息差（NIM）作为子指标纳入评分（预留权重已在 `indicators.yaml` 注释中）。
3. **前端 Streamlit 页面与估值新指标展示对齐**：
   - 确认个股分析页五维明细雷达图、估值分析卡片能够完整渲染新增的 `PB_INDUSTRY_PERCENTILE` 与 `PB_ROE_MARGIN` 的 raw/score 及解释文本。
4. **净息差字段核对**：东财接口 NIM 已入库，但尚未与银行年报披露值抽查核对口径；建议抽查 2~3 家。
5. **核心一级资本充足率**：东财接口只有总资本充足率（NEWCAPITALADER），核心一级暂空；若需要，从年报补充。
6. **Tushare 分红历史**：限频 1 次/小时，当前分红走 AKShare；Tushare 通道已修复可用，运行 `每日更新` 会逐步幂等补齐。
7. **调度器与生产部署**：`scheduler/` 生产对接 APScheduler，编写 Docker/PostgreSQL 生产迁移脚本（Alembic）。

## 7. 已知问题 / 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| GitHub push 报 Connection reset | 本机网络访问 GitHub 不稳定 | 本地提交均在，稍后 `git push origin main` |
| Tushare 报“频率超限” | 免费档限频极严 | 代码已解耦，跳过即可，下次幂等补齐 |
| AKShare 报“已更名/无属性” | 版本升级改接口名 | 看报错提示的新接口名，改 akshare_adapter.py |
| 评分全部“暂不形成建议” | 通常为关键指标缺失 | 查 bank_indicators 是否入库、data_available_date 是否 ≤ 评分日 |
| SQLite 报 NOT NULL id | BigInteger 主键已做 with_variant 兼容 | 勿删除 models.py 中的 variant 写法 |
| 分红入库报 UNIQUE constraint failed | 唯一键为 stock_code+ex_dividend_date，同年度多笔独立分红是正常数据；若报错说明采集器幂等键与约束不一致 | 核对 dividend_collector 的 existing 键是否与 models.py 约束一致 |
| 市场周期/动量类指标数值异常 | 取数用了 `asc + limit` 取到最旧数据 | 改为 `desc + limit` 后 `reversed`，见 calculate_scores._closes |
| 密码含特殊字符导致连库失败 | 已改 URL.create 自动编码 | 若仍失败，检查 .env 中是否有多余引号/空格 |
| 每日更新批量报 push2 断开连接 | 东财行情接口 IP 限流；逐只无间隔请求+快速重试触发，等待期继续请求会延长封禁（实测重度时 1.5 小时+） | 静默数小时或换网络后重跑；防抖已内置（股票间 10 秒间隔 + 60/180/300 秒退避），仍触发则调大 REQUEST_INTERVAL_SECONDS |
| 双击 .bat 闪退（报"此时不应有 :"等乱码命令） | ① `if (...)` 括号块内 `set /p` 提示文字含未转义括号，右括号被当成块结束；② .bat 为 LF（Unix）换行 | 提示文字括号需写成 `^(...^)`；换行统一 CRLF。三个 .bat 已于 2026-12-01 修复，新建 .bat 时注意（编辑工具勿改回 LF） |

**已解决（2026-12-02）**：平安银行（000001）此前因东方财富限流漏更，已通过 Tushare 补入 3 条行情。混合数据源全量更新退出码为 0，10 家银行行情与 PB 最新日期均为 2026-12-02，当日 10 家评分完成。单元测试 49 项通过（含新增 4 项：成交额单位与幂等、坏行情回滚、PB 窗口过滤与保留历史、采集失败退出码）。后续双击「每日更新.bat」按新数据源执行。

## 8. 关键文件索引

- `TASKS.md` — 全量开发清单（Sprint 1-7，含完成状态）
- `docs/CODE_REVIEW.md` — **代码审查报告**：36 项发现、三轮修复状态、未审查文件清单、剩余待修项
- `docs/mvp_validation.md` — 最小 MVP 验证记录
- `docs/deployment.md` — 部署文档（Docker/备份/故障处理）
- `docs/reports/score_group_returns.md` — 评分分组收益验证报告
- `configs/*.yaml` — 全部业务参数（banks/indicators/scoring/decision_rules/data_sources）
- `src/bank_thermometer/collectors/` — 采集层（akshare/tushare 适配器 + 各采集器）
- `src/bank_thermometer/scoring/ decision/` — 评分、风险、决策引擎
- `src/bank_thermometer/services/` — 页面数据组装：indicator_detail_service（五维子指标明细与扣分原因）、dividend_detail_service（股息明细）、dashboard/score/stock/data_quality
- `scripts/calculate_scores.py` — 评分主逻辑：**子指标计算与 trace 在此**，权重从 configs/indicators.yaml 读取；改权重改配置，改评分规则先看这个文件
- `scripts/` — 运维脚本（init_db/import_history/update_daily/calculate_scores/backfill/validate）
- 两份原始需求文档（产品需求与技术概要设计 / 软件工程设计与开发实施规范）在仓库根目录，**改架构前先读**。
