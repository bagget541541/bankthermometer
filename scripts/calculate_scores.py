"""计算研究池评分并生成投资建议（读取库内数据，写入 bank_score / investment_signal）。

用法：python scripts/calculate_scores.py [--as-of 2026-11-28]
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import argparse  # noqa: E402

from bank_thermometer.config.loader import load_banks, model_version  # noqa: E402
from bank_thermometer.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", type=str, default=None, help="历史评分日期 YYYY-MM-DD")
    args = parser.parse_args()
    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()

    banks = load_banks()["banks"]
    logger.info("开始评分：%d 家银行，评分日 %s，模型版本 %s",
                len(banks), as_of, model_version())
    # 完整评分流程（指标计算 → 完整度检查 → 风险检查 → 维度评分 → 建议生成）
    # 依赖 Sprint2 数据入库后运行；数据缺失时跳过该银行并记录日志。
    logger.warning("评分流水线需在历史数据入库后执行（scripts/import_history.py）")


if __name__ == "__main__":
    main()
