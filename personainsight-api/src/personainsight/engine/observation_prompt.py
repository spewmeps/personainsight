"""Render both directions of the evidence map from the worker's live registry."""

from personainsight.models.registry import GROUP_DEFS, OBSERVATIONS, PROFILES, SOURCES

FIELD_NAMES = {
    "technical_interest": "focus",
    "task": "current_focus",
    "interaction_preference": "preferences",
}
SCOPES = {
    FIELD_NAMES.get(rule.calculator, rule.code): rule
    for rule in OBSERVATIONS.values()
    if rule.enabled and "prompt" in rule.parameters
}
NUMBERS = {rule.code: str(i) for i, rule in enumerate(SCOPES.values(), 1)}
MEMORY_SOURCES = {
    "follow_academic": "明确关注",
    "follow_tech": "明确关注",
    "subscribe": "明确关注",
    "question": "明确关注、长期偏好",
}


def evidence_map():
    lines = [
        "你负责从个人行为记录提取可追溯的观察。以下是完整业务映射，只输出本次指定的观察和记忆字段，tasks 为空时仍须完成明确关注提取。",
        "方向编号｜认知分组｜观察方向｜输出键",
    ]
    for field, rule in SCOPES.items():
        lines.append(
            f"{NUMBERS[rule.code]}｜{GROUP_DEFS[rule.group]['name']}｜{rule.name}｜{field}"
        )
    lines.append("来源ID 名称｜主证据方向｜辅助方向｜可提取记忆（- 表示无）")
    for code, source in SOURCES.items():
        if not source.enabled:
            continue
        primary, auxiliary = [], []
        for rule in SCOPES.values():
            if code in rule.sources:
                dest = auxiliary if code in rule.auxiliary else primary
                dest.append(NUMBERS[rule.code])
        lines.append(
            f"{source.id:02} {source.name}｜{','.join(primary) or '-'}｜{','.join(auxiliary) or '-'}｜{MEMORY_SOURCES.get(code, '-')}"
        )
    lines.extend(
        [
            "记忆与观察独立。07、13、14 和主题关注关系由程序提取。18 的明确关注仅从 follow_candidates 提取到 follows，不放入 memories。长期偏好只选经同意的本人原话，不从行为推测。",
            "下游画像用途（本次不生成画像）",
        ]
    )
    for profile in PROFILES.values():
        if not profile.enabled:
            continue
        inputs = {
            "interests": ["明确关注"],
            "preferences": ["长期偏好"],
            "identity_expertise": ["基本资料"],
        }.get(profile.code, [])
        inputs.extend(
            NUMBERS[k] + ("（按需）" if k == "cooperation" else "")
            for k in profile.observations
            if k in NUMBERS
        )
        lines.append(profile.name + " ← " + "、".join(inputs))
    lines.append(
        "source_id 表示来源类别，方向编号表示用途。refs 只能填 records 的记录编号，至少引用一条本方向 primary_refs 主证据。辅助记录只能补充同一事项，不能单独形成结论。"
    )
    return "\n".join(lines)


EVIDENCE_MAP = evidence_map()
