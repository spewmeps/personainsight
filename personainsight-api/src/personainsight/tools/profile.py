def get_profile(site) -> dict:
    """获取已发布的用户画像及证据编号。"""
    return site.profiles()


def get_preferences(site) -> dict:
    """读取已发布的用户偏好及证据编号。"""
    return {"preferences": site.profiles().get("preferences")}


def get_user_summary(site) -> dict:
    """按画像字段返回简短摘要，不包含证据明细。"""
    return {key: value["text"] for key, value in site.profiles().items()}


def submit_feedback(site, topic: str) -> dict:
    """纠正兴趣偏好，屏蔽当前用户可见的指定主题。"""
    return site.correct(topic)


def get_agent_state(site) -> dict:
    """读取当前请求的用户、业务时间、个性化开关及当前发布版本。"""
    return {
        "uid": site.uid,
        "dataset": site.dataset,
        "now": site.now.isoformat(),
        "personalization": site.get("personalization", True),
        "version": site.manifest()["version"],
    }
