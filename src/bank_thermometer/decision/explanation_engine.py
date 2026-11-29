"""解释引擎：把评分与建议翻译为可读原因（见工程设计 9.5/11.4）。

所有AI/规则生成的结论都标记为模型分析意见，不伪装成客观数据。
"""


def explain_score(dimension_scores: dict[str, float | None],
                  weights: dict[str, float]) -> list[str]:
    """每个维度一行：得分/满分 + 强弱描述。"""
    labels = {
        "valuation": "估值吸引力",
        "dividend": "股息吸引力",
        "fundamental": "基本面质量",
        "asset_quality": "资产质量",
        "market_cycle": "市场与周期",
    }
    lines = []
    for dim, score in dimension_scores.items():
        full = weights.get(dim, 0)
        label = labels.get(dim, dim)
        if score is None:
            lines.append(f"{label}：数据缺失，未评分（满分{full}）")
        elif full <= 0:
            # 权重为 0 或缺失时不计算强弱比例，避免除零（审查 #32）
            lines.append(f"{label}：{score:.1f}（该维度权重为 0）")
        else:
            ratio = score / full
            strength = "较强" if ratio >= 0.75 else ("中性" if ratio >= 0.45 else "偏弱")
            lines.append(f"{label}：{score:.1f}/{full}（{strength}）")
    lines.append("以上为模型分析意见，不构成投资建议。")
    return lines


def explain_invalidation(risk_level: str, risks: list[str]) -> list[str]:
    """建议失效条件 = 通用条件 + 当前触发的风险。"""
    conditions = [
        "资产质量持续恶化",
        "盈利能力明显下降",
    ]
    if risk_level != "NORMAL":
        conditions.extend(risks)
    return conditions
