"""Build profile instructions and compact, field-local evidence."""

from personainsight.core.config import timestamp
from personainsight.engine.observation_prompt import NUMBERS
from personainsight.models.registry import OBSERVATIONS, PROFILES, SOURCES

DIRECT = {
    "identity_expertise": "基本资料",
    "interests": "M1明确关注",
    "preferences": "M2长期偏好",
}
SYSTEM = (
    "你是企业技术社区用户画像分析员，为内容推荐、个性化问答和专家匹配生成简洁的第三人称画像。"
    "只处理本次提供的字段。M1、M2是明确记忆，编号方向是行为观察。区分事实与推测，合并同义结论，同一来源不重复计作独立证明。"
    "冲突时优先最新有效的本人明确表达，时间不明时不猜先后。保留否定、例外及未决状态。"
    "previous仅供措辞参考，不作证据。不得新增事实、输出姓名、账号或工号。证据少时简写，不为凑字数扩写，遵守max_chars。"
    '以字段名为键，值为{"text":"画像","refs":[1]}。仅引用本字段evidence中实际采用的全部编号，不引用方向编号。无依据返回空文本和空数组。'
)


def direction(code):
    return NUMBERS.get(code, "") + OBSERVATIONS[code].name


def instruction(field):
    model = PROFILES[field]
    inputs = [DIRECT[field]] if field in DIRECT else []
    inputs.extend(
        direction(code) + ("（按需）" if code == "cooperation" else "")
        for code in model.observations
        if OBSERVATIONS[code].enabled
    )
    return f"{field}（{model.name}）← {'、'.join(inputs)}。{model.prompt or model.rule}"


def evidence(kind, claim, index):
    refs = sorted(set(claim["refs"]))
    sources = set()
    times = []
    for key in refs:
        if key in index:
            code, at = index[key][:2]
            if code in SOURCES:
                sources.add(SOURCES[code].name)
            elif code == "relation":
                sources.add("主题关注关系")
            if at:
                times.append(at)
    item = {"type": kind, "text": claim["text"]}
    if sources:
        item["sources"] = sorted(sources)
    if times:
        item["latest_at"] = max(times, key=timestamp)
    for key in ("topic", "expertise", "article_count"):
        if claim.get(key):
            item[key] = claim[key]
    return item, refs
