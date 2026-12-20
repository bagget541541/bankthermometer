"""指标标准化：规则评分（分段线性/分段映射），不使用机器学习（见工程设计 9.2）。"""

from bank_thermometer.config.loader import load_scoring


def score_from_thresholds(value: float | None, thresholds: list[list[float]]) -> float | None:
    """分段映射：thresholds 形如 [[下限, 得分], ...]，按下限递增排序。

    值落在相邻两档之间时线性插值；None 返回 None。
    """
    if value is None:
        return None
    if value <= thresholds[0][0]:
        return float(thresholds[0][1])
    for i in range(1, len(thresholds)):
        lo_s, lo_score = thresholds[i - 1]
        hi_s, hi_score = thresholds[i]
        if value <= hi_s:
            if hi_s == lo_s:
                return float(hi_score)
            ratio = (value - lo_s) / (hi_s - lo_s)
            return float(lo_score + (hi_score - lo_score) * ratio)
    return float(thresholds[-1][1])


def pb_percentile_score(pb_percentile: float | None) -> float | None:
    """PB历史分位 → 得分（分位越低得分越高）。

    使用分段线性插值（score_from_thresholds）：
    例如 [0.25, 75] 到 [0.75, 50]，在常态分位区间平滑过渡，
    既保留高低估吸引力区分，又避免极端线性惩罚或阶梯跳跃。
    None 返回 None。
    """
    table = load_scoring().get("pb_percentile_scoring", [])
    if pb_percentile is None:
        return None
    thresholds = [list(t) for t in table]
    if not thresholds:
        # 配置期报错而非运行期 IndexError（补审 #38）
        raise ValueError("configs/scoring.yaml 中 pb_percentile_scoring 配置为空或缺失")
    return score_from_thresholds(pb_percentile, thresholds)


def higher_better_score(value: float | None, bad: float, good: float) -> float | None:
    """连续型"越高越好"指标：bad 以下 0 分，good 以上 100 分，中间线性。"""
    if value is None:
        return None
    if value <= bad:
        return 0.0
    if value >= good:
        return 100.0
    return (value - bad) / (good - bad) * 100.0


def lower_better_score(value: float | None, good: float, bad: float) -> float | None:
    """连续型"越低越好"指标：good 以下 100 分，bad 以上 0 分。"""
    if value is None:
        return None
    if value <= good:
        return 100.0
    if value >= bad:
        return 0.0
    return (bad - value) / (bad - good) * 100.0
