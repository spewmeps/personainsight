"""Ground domain assessments in active, cited business records."""

import re

from personainsight.engine.lifecycle.policy import category

# A model may summarize experience, but must not grant a grade or designation.
GRADE = re.compile(
    r"高级专家|资深专家|领域专家|首席专家|技术专家|专家候选|专家级|领军人物|技术骨干|正式认定专家"
)
DOMAIN_FIELDS = (
    "title",
    "domain",
    "direction",
    "topic",
    "root",
    "element",
    "shelf",
    "asset",
    "skill",
    "subject",
    "project",
    "scope",
    "summary",
    "detail",
    "challenge",
    "description",
    "technical_elements",
    "contribution",
    "evidence",
    "participation",
    "activity",
)
ROLES = {
    "根技术领军/成员": "root",
    "技术货架负责人": "shelf",
    "技术要素Owner": "element",
    "接口专家领域": "domain",
}


def assessment(domain, rows):
    if not isinstance(domain, str) or not 2 <= len(domain.strip()) <= 64:
        return None
    domain = domain.strip()
    roles = set()
    results = set()
    appointments = set()
    formal = False
    technologies = set()
    leadership = False
    grounded = False
    for row in rows:
        row = {**row.get("article", {}), **row}
        if not any(domain in str(row.get(k) or "") for k in DOMAIN_FIELDS):
            continue
        grounded = True
        tags = row.get("technical_elements", [])
        if isinstance(tags, str):
            tags = re.split(r"[,，、;；]", tags)
        if isinstance(tags, list):
            technologies.update(
                t.strip()
                for t in tags
                if isinstance(t, str) and 0 < len(t.strip()) <= 64
            )
        kind = category(row)
        role = str(row.get("role") or "")
        if kind in ROLES and row.get(ROLES[kind]):
            if kind == "根技术领军/成员":
                if role not in (
                    "领军人物",
                    "根技术领军人物",
                    "领军",
                    "负责人",
                    "核心成员",
                    "成员",
                    "普通成员",
                ):
                    continue
                roles.add("根技术" + role.removeprefix("根技术"))
                leadership |= "领军" in role or role == "负责人"
            elif kind == "接口专家领域":
                if role not in ("接口专家", "领域专家", "高级专家", "技术专家"):
                    continue
                formal = True
                roles.add(role)
            else:
                roles.add(kind)
                leadership = True
            appointments.add(kind)
        if kind == "擅长领域" and row.get("reviewer") and row.get("evidence"):
            results.add(kind)
        contribution = row.get("contribution") or row.get("participation")
        outcome = row.get("outcome")
        if (
            kind in ("创新先锋", "火花奖", "难题揭榜")
            and contribution
            and outcome
            and not re.search(
                "流程中|提名|候选|未入|未获|待验收|入围|申报|目标|计划|未完成",
                str(outcome),
            )
            and not re.search(
                "材料撰写|资料整理|仅参与|参会|报名|无贡献", str(contribution)
            )
        ):
            results.add(kind)
    if not grounded:
        return None
    if formal:
        grade = "正式认定专家"
    elif leadership and results and (len(appointments) >= 2 or len(results) >= 2):
        grade = "高级领域专家候选"
    elif appointments and results:
        grade = "领域专家候选"
    elif len(results) >= 2:
        grade = "专业技术骨干候选"
    else:
        grade = "证据不足"
    return {
        "domain": domain,
        "expert_assessment": grade,
        "assessment_type": "explicit"
        if formal
        else "inferred"
        if grade != "证据不足"
        else "insufficient",
        "verified_roles": sorted(roles),
        "technical_elements": sorted(technologies)[:12],
        "evidence_strength": "high"
        if formal or grade == "高级领域专家候选"
        else "low"
        if grade == "证据不足"
        else "medium",
    }
