# A股银行股投资温度计系统

面向A股银行股的量化投资研究系统：数据采集 → 指标计算 → 五维评分（投资温度）→ 投资建议 → 收益模拟 → 历史回测。

## 研究范围

首期10家银行（股份制银行、城商行、农商行），见 `configs/banks.yaml`。
首期端到端闭环先跑通：招商银行、兴业银行、宁波银行、江苏银行。

## 技术栈

- Python 3.10+ / Pandas / NumPy
- PostgreSQL 16 + SQLAlchemy 2.x + Alembic
- 数据源：AKShare（主）、Tushare（补充），适配器模式隔离
- 应用：Streamlit + Plotly
- 调度：APScheduler
- 测试：Pytest

## 快速开始（Windows 一键脚本）

- `启动应用.bat`：启动 Streamlit 应用（浏览器访问 http://localhost:8501）
- `每日更新.bat`：更新当日行情与估值数据、重新计算评分，并补算月末历史评分

两个脚本均使用 SQLite 模式（dev.db），双击即可运行。

`每日更新.bat` 启动时会显示上次完整更新成功的时间，便于决定是否需要再次更新。
运行后可直接打开 `logs/daily_update_last_success.log` 查看最近成功时间；
`logs/daily_update.log` 追加记录每次开始、成功或失败的时间及失败步骤。
只有三个步骤全部成功才更新最近成功时间；失败不会覆盖此前的成功记录。
日志中的时间使用本机时间，首次启用前的更新无法追溯；脚本不自动限制更新频次。
上述日志仅记录运行状态和时间，详细报错仍需查看运行窗口。
若日志目录无法创建或写入，脚本会提示检查目录权限和磁盘空间，并以失败状态退出。

### 最小 MVP 验证（SQLite，免装 PostgreSQL）

```bash
pip install -e ".[dev]"

# 1. 初始化表结构 + 研究池（SQLite 回退，无需数据库服务）
DB_URL=sqlite:///dev.db python scripts/init_db.py

# 2. 导入 4 家试点银行近5年行情与估值（AKShare 实时接口）
DB_URL=sqlite:///dev.db python scripts/import_history.py

# 3. 计算评分并生成投资建议
DB_URL=sqlite:///dev.db python scripts/calculate_scores.py

# 4. 启动应用
DB_URL=sqlite:///dev.db streamlit run app/main.py
```

> Windows PowerShell 下环境变量用 `$env:DB_URL="sqlite:///dev.db"` 设置。

### 完整部署（PostgreSQL）

```bash
pip install -e ".[dev]"

# 环境变量
cp .env.example .env

# 数据库
docker compose up -d db

# 初始化数据库
python scripts/init_db.py
```

## 项目结构

核心业务代码位于 `src/bank_thermometer/`：

- `collectors/` 数据源适配与采集（AKShare/Tushare）
- `processors/` 数据标准化与质量检查
- `repositories/` 数据库访问层
- `indicators/` 指标计算引擎（估值、股息、基本面、资产质量、市场周期）
- `scoring/` 五维评分引擎与风险引擎
- `decision/` 投资建议与仓位建议
- `simulator/` 收益情景模拟
- `backtest/` 历史回测
- `services/` 应用层业务服务
- `scheduler/` 定时任务

`app/` 只负责 Streamlit 界面；业务参数在 `configs/`；测试在 `tests/`。

## 开发约定

详见 `TASKS.md` 与《软件工程设计与开发实施规范.md》。要点：

- 所有历史计算必须支持 `as_of_date`，禁止未来数据泄漏。
- 评分参数全部配置化，不硬编码。
- 所有数据保留来源、采集时间、公告日期、可用日期。
- 每个功能完成后运行测试并提交 Git。
