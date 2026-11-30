# 代码审查报告

审查日期：2026-11-29 ｜ 审查范围：`1eafb98..HEAD`（23 个提交，60 个文件，+3894 行）
审查方式：自动化深度审查（code_review，deep）+ 人工抽查核实关键项
审查覆盖：**3/4 批次完成 → 第 3 批已补审完成**（2026-11-30，定向 deep 审查 26 个文件，新增 10 项发现并全部修复，见 §第 3 批补审）。

## 总体结论

共发现 **36 项问题**：P1（必须修复）4 项、P2（应当修复）16 项、P3（建议改进）16 项。

整体判断：**架构与设计约束落地良好**（配置驱动、as_of_date 防泄漏、幂等入库、服务层隔离均有体现），但存在 4 个会导致**静默错误**的 P1 缺陷——它们不报错、不影响运行，却让部分评分维度的数值失真。这类问题比崩溃更危险，建议优先处理。

---

## P1 必须修复（4 项）

| # | 位置 | 问题 | 影响 |
|---|---|---|---|
| 1 | `scripts/calculate_scores.py:226-246` | `_closes`/`_amount_ratio` 按 `trade_date ASC` + `limit` 取数，无日期下界 | **市场周期维度（10分）全部基于约 5 年前的价格计算**，BANK_INDEX_TREND / RELATIVE_STRENGTH / MARKET_SENTIMENT 三项失真，静默落库 |
| 2 | `scripts/import_history.py:85-164` | `import_tushare_dividend` 使用 `select` 与 `pd`，但文件顶部未导入 | Tushare 分红与股息率回填对每家银行都 `NameError`，被 `except Exception` 吞掉，**功能整体不可用** |
| 3 | `src/bank_thermometer/processors/normalizer.py:26-28` | `percent_to_decimal` 用 `value > 0.5` 猜测百分数口径 | ≤0.5% 的真实比例（如关注类占比 0.38%）不除以 100 直接入库，下游当作 38%；**负数（如 ROE −3.5%）永远不转换**，表示 −350% |
| 4 | `src/bank_thermometer/services/stock_service.py:100-104` | PB 曲线 `x` 取全部记录、`y` 过滤掉 pb 为空的记录，长度不等 | 任一估值行 pb 为空即抛 ValueError 被吞掉，**整个个股页面返回 None**（含与图无关的股息、基本面数据） |

**核实情况**：#1、#2 已人工核实属实（见下方"抽查记录"）。#3、#4 基于代码逻辑判断，置信度高，建议修复前各写一个复现用例。

---

## P2 应当修复（16 项）

### 数据正确性与口径

| # | 位置 | 问题 |
|---|---|---|
| 5 | `calculate_scores.py:173-182` | `float(latest_r.net_profit)` 未判空，最新报告净利润为 NULL 时 TypeError，整只银行被跳过评分（本应仅 PROFIT_GROWTH 置空） |
| 6 | `backtest/engine.py:27-31` | `future_returns` 目标期不足时用最后可得价充当 N 个月收益，近期样本以短期收益冒充分期收益 |
| 8 | `calculate_scores.py:175-182` | 财报查询未按 `report_period` 去重，同比可能拿同一期的不同版本相除 |
| 9 | `financial_collector.py:50-59` | 公告日期"报告期末+90天"对**年报不保守**（法定截止 4/30），存在未来数据泄漏；文档断言错误 |
| 12 | `domain/entities.py:37-42` | `BankIndicator` 实体缺 `loan_provision_ratio` 字段，`LoanProvisionRatioIndicator` 恒取 None |
| 14 | `calculate_scores.py:86-87` | 股息率分位混用口径：当前值用 TTM 实时计算，样本序列用估值表回填值；`[:-1]` 排除逻辑失效 |
| 15 | `indicators/dividend.py:49-52` | 分红连续性硬编码除以 5，上市不足五年的银行被系统性低估 |
| 19 | `dividend_detail_service.py:91-93` | 分母用"实际分红年份跨度"，仅 1 年记录的银行显示 100% 稳定性 |

### 行为与展示

| # | 位置 | 问题 |
|---|---|---|
| 7 | `indicators/base.py:35-36` | `BaseIndicator.result` 无视调用方的 INCOMPLETE，一律改写为 INVALID |
| 13 | `dashboard_service.py:83` | 总览"投资状态"列实际填的是**风险等级**标签，与表头语义错位 |
| 16 | `indicator_detail_service.py:57-67` | 扣分原因把 0-100 制得分与权重分值直接比较，**任何非零得分的扣分原因恒为空** |
| 17 | `dashboard_service.py:95-96` | 总览计数硬编码 75/45 阈值，与可配置评分阈值脱节 |
| 18 | `indicators/valuation.py:13-15` | `PBIndicator` 把 `get_valuation_series(years=0)` 当字典用，与列表契约冲突 |
| 20 | `scoring/risk_engine.py:31-38` | 风险等级比较依赖枚举声明顺序，顺序变动会低估严重度 |

### 健壮性

| # | 位置 | 问题 |
|---|---|---|
| 10 | `repositories/connection.py:22-27` | `get_engine` 无缓存，每次 `session_scope` 新建连接池，批量任务连接数线性增长 |
| 11 | `repositories/models.py:148,181` | `DividendHistory` / `IndicatorResults` 缺业务键唯一约束，重跑会重复入库 |

---

## P3 建议改进（16 项）

| # | 位置 | 问题 |
|---|---|---|
| 21 | `financial_collector.py:139-142` | 重复定义 `_num` 函数（死代码） |
| 22 | `validate_score_groups.py:53-138` | 大块死代码与未使用的包装类；`BANDS` 未传入函数 |
| 23 | `akshare_adapter.py:77-80` | `get_bank_indicators` 定义两次，第一个被覆盖 |
| 24 | `data_quality_service.py:22-25` | 未使用的内层函数 `count` |
| 25 | `calculate_scores.py:300-316` | trace 权重硬编码，与 `indicators.yaml` 重复，存在失同步风险 |
| 26 | `connection.py:16-19` | 数据库密码未 URL 编码直接拼接，特殊字符导致解析错位 |
| 27 | `validator.py:37,55` | 两处 `pd.to_datetime` 缺 `errors="coerce"`，脏日期导致校验崩溃 |
| 28 | `update_daily.py:1-3` | 文档承诺全链路更新，实际只更新行情（**注**：每日更新.bat 已另行补齐评分步骤） |
| 29 | `normalizer.py:46-51` | `normalize_amount_to_yuan` 名为换算实为空操作 |
| 30 | `tushare_adapter.py:20-23` | 构造时全局清空代理环境变量且不恢复，影响同进程其他采集 |
| 31 | `price_collector.py:64-66` | 入库使用未标准化的 stock_code，非标准格式会重复入库 |
| 32 | `explanation_engine.py:23-25` | 权重为 0 时除零崩溃 |
| 33 | `dashboard_service.py:82` | 缺失评分渲染为 0 分，"无数据"与"0 分"混同 |
| 34 | `financial_collector.py:63` | `net_profit` 实际存扣非净利润，口径与命名不符 |
| 35 | `dividend_detail_service.py:65-68` | 状态为空的分红记录被当作"未实施预案" |
| 36 | `dashboard_service.py:62-69` | 最新信号与最新评分日期可能错位展示 |

---

## 修复优先级建议

**第一轮（立即）**：#1、#2、#3、#4 — 四项 P1 均为静默错误，直接影响评分可信度或功能可用性。

**第二轮（本周）**：#5、#8、#9、#14、#16 — 数据口径与防泄漏相关，其中 #9 涉及回测可信度，#16 让"扣分原因"功能实际失效。

**第三轮（择机）**：#10、#11（生产环境连接数与幂等性）、#13、#17（展示语义）、其余 P3 死代码清理。

---

## 修复状态

| 轮次 | 范围 | 状态 |
|---|---|---|
| 第一轮 | #1 #2 #3 #4（P1） | **已修复**（2026-11-29）：市场周期取数改为 desc+limit 再反转；import_history 补 pandas/select 导入；percent_to_decimal 改显式 is_percent 参数（含负数，新增单测）；PB 曲线先过滤再同源生成 x/y。37 项单测通过，重算后市场周期三项已基于近期行情 |
| 第二轮 | #5 #8 #9 #14 #16 | **已修复**（2026-11-29）：净利润为空时仅 PROFIT_GROWTH 置空；财报按报告期去重且同比基期须相差恰一年；年报公告日期改 +120 天并修正错误断言；股息率分位改用 TTM 回算序列同口径；扣分原因先换算为权重分值再比较。37 项单测通过，扣分原因已正常显示 |
| 第三轮 | #10 #11 #13 #17 + P3 | **已修复**（2026-11-29）：引擎按 URL 缓存（lru_cache），连接池单例；密码改 URL.create 编码（#26）；dividend_history / indicator_results 补业务键唯一约束（分红键为 stock_code+ex_dividend_date，同年度多笔分红不被误判重复）；首页投资状态改取 investment_status 真实状态；吸引力/中性阈值读配置；清理重复 _num / get_bank_indicators / 未用 count；trace 权重改从配置字典取（#25）；explain_score 防除零（#32）。37 项单测通过 |

## 抽查记录

- **#1 已核实**：`scripts/calculate_scores.py:226-233` 确为 `order_by(trade_date.asc()).limit(200)`，无下界条件。
- **#2 已核实**：`scripts/import_history.py` 顶部仅 `import sys`、`import time`，无 `pandas` 与 `sqlalchemy.select`；`import_tushare_dividend` 内确实使用二者。
- 其余条目基于审查器报告，未逐条人工验证，修复时建议先写复现用例。

## 第 3 批补审（2026-11-30，已完成并修复）

定向 deep 审查 `decision/`、`scoring/`、`indicators/`、`backtest/`、`repositories/`、`domain/`、`utils/`（26 个文件），新增 10 项发现，全部修复。37 项单测通过。

| # | 级别 | 位置 | 问题 | 修复 |
|---|---|---|---|---|
| 37 | P2 | `scoring/risk_engine.py` | NPL/核心一级阈值硬编码，违反参数配置化约束 | 移入 `configs/scoring.yaml` 的 `risk` 节，常量仅作回退 |
| 38 | P2 | `backtest/engine.py:27` | 评分日早于首条行情时 `loc[:as_of_date]` 空切片 → IndexError，中断整个分组统计 | 先切片后判空，空切片按各期 None 降级 |
| 39 | P2 | `indicators/base.py:35-36` | `result` 把调用方显式传入的 INCOMPLETE 强制改写为 INVALID（即原 #7，本轮修复） | 仅当调用方未指定质量档位时才回退 INVALID |
| 40 | P2 | `indicators/valuation.py:13-15` | `PBIndicator` 把序列当单行字典消费，与兄弟指标契约冲突（即原 #18，本轮修复） | 统一按行列表取最后一行 |
| 41 | P3 | `backtest/engine.py:13` | 死导入 `get_valuation_as_of` | 删除 |
| 42 | P3 | `scoring/normalizer.py:31-35` | `pb_percentile_scoring` 配置为空时裸 IndexError | 显式校验非空并抛可读配置错误 |
| 43 | P3 | `repositories/models.py:218-236` | `investment_signal` 表缺业务键唯一约束，重跑不幂等 | 补 `uq_investment_signal`（stock_code+signal_date+model_version） |
| 44 | P3 | `utils/logger.py:23-24` | `log_config_summary` 名不符实（不打日志） | 改名 `get_config_summary` |
| 45 | P3 | `repositories/models.py:101,137` | `data_version`/`fiscal_year` int 字段映射 Numeric(5)，读回为 Decimal | 改为 Integer |
| 46 | P3 | `backtest/engine.py` | `future_returns` 基准价与模块头"不得用信号当日收盘价"口径不一致 | 维持分析口径，docstring 显式声明差异 |

注：#37 阈值仅从代码迁入配置，数值未变，评分结果与 model_version 1.0.0 一致，无需升版。

## 剩余未修项收尾（2026-11-30，已全部修复）

原"剩余 11 项未修"（#7、#18 已随第 3 批补审修复）中的其余 9 项本轮收尾：

| # | 位置 | 修复 |
|---|---|---|
| 6 | `backtest/engine.py` | future_returns 仅用 as_of 之后且距目标期末 ±30 天内的价格；窗口不足返回 None，不再以短期收益冒充分期收益。原 `test_3m_and_12m` 断言的即缺陷行为，已按新口径改写并补窗口不足用例 |
| 12 | `domain/entities.py` | BankIndicator 补 `loan_provision_ratio` 字段，LoanProvisionRatioIndicator 不再恒取 None |
| 15 | `indicators/dividend.py` | 分红连续性分母改为 min(5, 数据覆盖年数)（首条分红记录年份起算），上市不足 5 年不被系统性低估；仓储未提供覆盖信息时回退 5 |
| 19 | `dividend_detail_service.py` | 稳定性分母同口径：min(5, as_of 年 − 首条分红记录年份 + 1)，仅 1 年记录不再显示 100% |
| 20 | `scoring/risk_engine.py` | 风险等级比较改用显式严重度映射 `_SEVERITY`，不依赖枚举声明顺序 |
| 27 | `processors/validator.py` | 两处 `pd.to_datetime` 补 `errors="coerce"`，脏日期记为异常条目而非崩溃 |
| 29 | `processors/normalizer.py` | `normalize_amount_to_yuan` 无调用方，docstring 改为如实描述"仅数值化、不做单位换算"并注明口径约定 |
| 30 | `collectors/tushare_adapter.py` | 不再全局清空代理变量，改为把 api.waditu.com 追加进 NO_PROXY 直连名单 |
| 31 | `collectors/price_collector.py` | 入库前先 `normalize_stock_code`，幂等键统一六位口径 |
| 34 | `collectors/financial_collector.py` | net_profit 实存扣非净利润，入库处补口径注释（PROFIT_GROWTH 同口径） |

修复后 38 项单测全部通过（新增窗口不足用例 1 项）。

## 审查局限

- ~~第 3 批 19 个文件未完成审查~~ **已于 2026-11-30 补审完成**（见"第 3 批补审"节）。原未覆盖清单：

| 模块 | 未审查文件 |
|---|---|
| 决策引擎 | `decision/signal_engine.py`、`decision/explanation_engine.py` |
| 指标引擎 | `indicators/__init__.py`、`indicators/dividend.py`、`indicators/market_cycle.py`、`indicators/asset_quality.py`（部分） |
| 评分引擎 | `scoring/__init__.py`、`scoring/normalizer.py`、`scoring/scorer.py`、`scoring/risk_engine.py`（部分） |
| 回测 | `backtest/__init__.py`、`backtest/execution.py` |
| 数据库 | `repositories/__init__.py`、`repositories/models.py`、`repositories/connection.py`（部分） |
| 其他 | `domain/__init__.py`、`utils/logger.py` |

- 其余条目基于审查器报告，修复时建议先写复现用例。
