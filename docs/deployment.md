# 部署文档

## 1. 环境要求

- Python 3.10+
- PostgreSQL 16（或兼容版本）
- 无需 GPU，MVP 阶段 CPU 即可

## 2. 本地部署

```bash
# 安装依赖
pip install -e ".[dev]"

# 环境变量
cp .env.example .env   # 修改数据库密码

# 数据库
docker compose up -d db

# 初始化表结构与研究池
python scripts/init_db.py

# 导入历史数据（行情/估值/财务/分红）
python scripts/import_history.py

# 计算评分并生成投资建议
python scripts/calculate_scores.py

# 启动应用
streamlit run app/main.py --server.port 8501
```

## 3. Docker Compose 部署

三个服务：`db`（PostgreSQL）、`app`（Streamlit）、`scheduler`（定时任务）。

```bash
export DB_PASSWORD=yourpassword
docker compose up -d
```

访问 `http://localhost:8501`。

## 4. 定时任务

- 每个交易日收盘后：更新行情 → 更新估值 → 质量检查 → 计算评分 → 生成建议 → 保存快照。
- 财报披露后：采集新报告 → 记录公告日期 → 重算指标与评分。
- 调度入口：`python -m bank_thermometer.scheduler.runner`（APScheduler）。

## 5. 数据安全与备份

- 数据库凭据只放环境变量，不入 Git。
- 定期备份：`pg_dump bank_thermometer | gzip > backup_$(date +%F).sql.gz`。
- 保留采集日志与模型配置历史（model_config 表），保证评分可复现。
- 对外部署时增加访问控制；不向 AI 服务发送账户持仓敏感信息。

## 6. 故障处理

- 采集失败：任务自动重试 3 次（递增等待），失败后保留原数据并允许人工重跑。
- 评分失败：不生成投资建议，记录失败原因。
- 数据库异常：事务自动回滚，任务标记失败。
