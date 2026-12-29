"""Bounded sync diagnostics. Never persist raw model responses, SQL or source data."""

import re
import traceback
from contextlib import contextmanager
from pathlib import Path

from personainsight.providers.llm import ModelOutputError


@contextmanager
def schedule_step(step, *, uid=None, dataset=None, run=None):
    """Attach only known scheduling metadata. Keep the innermost failing step."""
    try:
        yield
    except Exception as exc:
        if not hasattr(exc, "schedule_step"):
            parts = [step]
            if uid is not None and re.fullmatch(r"[0-9]{1,20}", str(uid)):
                parts.append(f"用户 ID {uid}")
            if dataset in ("baseline", "extended"):
                parts.append(f"数据集 {dataset}")
            if isinstance(run, int) and run > 0:
                parts.append(f"用户任务 #{run}")
            exc.schedule_step = " · ".join(parts)
        raise


def type_reason(msg):
    # Only render known Python types and operators, never arbitrary exception text.
    types = r"(NoneType|int|float|Decimal|str|dict|list|tuple|bytes|datetime|bool|set)"
    match = re.fullmatch(
        rf"(?:unsupported operand type\(s\) for ([+*/%-]+):|'([<>]=?)' not supported between instances of) '{types}' and '{types}'",
        msg,
    )
    if match:
        op, comparison, left, right = match.groups()
        return (
            f"{left} 和 {right} 无法进行 {op or comparison} 运算，请检查空值和字段类型"
        )
    if re.fullmatch(rf"Object of type {types} is not JSON serializable", msg):
        return f"{msg.split()[3]} 类型无法直接写入 JSON，请先转换数据类型"
    if "'NoneType' object is not iterable" == msg:
        return "需要一组数据，实际收到空值"
    if msg == "'NoneType' object is not subscriptable":
        return "读取字段或列表元素时遇到空值"
    return "数据类型不匹配，请检查该步骤的输入和参数"


def diagnostic(exc, stage="同步", debug=False):
    code = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    reason = {
        "42P01": "表不存在，请检查来源表和 schema",
        "42703": "字段不存在，请核对来源表结构",
        "42501": "没有访问表或更新 is_flash 的权限",
        "22007": "时间格式无效，请检查 update_time",
        "22008": "日期超出范围，请检查 update_time",
        "23505": "唯一键冲突",
        "23502": "必填字段为空",
        "22001": "字段长度超限",
        "40001": "并发写入冲突，可重试",
        "40P01": "数据库死锁，可重试",
    }.get(code, "")
    info = [stage, type(exc).__name__]
    if code:
        info.append(f"SQLSTATE={code}")
        diag = getattr(exc, "diag", None)
        # Missing relations/columns are usually absent from structured diagnostics.
        if code in {"42P01", "42703", "42501"}:
            identifier = re.search(
                r'(?i)(?:relation|table|column|schema) "?([a-z_][a-z0-9_.]{0,126})"?(?: |$)',
                str(exc).split("\n", 1)[0],
            )
            if identifier:
                info.append(identifier.group(1))
        for key in ("schema_name", "table_name", "column_name", "constraint_name"):
            value = getattr(diag, key, None)
            if isinstance(value, str) and value.replace("_", "").isalnum():
                info.append(value[:96])
    if status:
        info.append(f"HTTP {status}")
        reason = {
            401: "检查服务凭据",
            403: "检查服务权限",
            429: "上游服务配额不足",
        }.get(status, "检查模型服务、参数和网络")
    if isinstance(exc, (ValueError, RuntimeError, TypeError, KeyError, AttributeError)):
        msg = str(exc)
        if re.fullmatch(
            r"模型返回向量维度为 (?:空|[0-9]+)，与 VECTOR_DIMENSION=[0-9]+ 不一致", msg
        ):
            reason = msg
        elif msg.startswith("Invalid isoformat string"):
            reason = "日期格式无效，请检查 update_time 或 occurred_at"
        elif isinstance(exc, KeyError):
            reason = "缺少字段或来源类型不支持"
            if exc.args and exc.args[0] in (
                "role",
                "consent",
                "session_id",
                "message_id",
                "record_id",
                "article_id",
                "content",
            ):
                reason += f" ({exc.args[0]})"
        elif isinstance(exc, TypeError):
            reason = type_reason(msg)
        elif isinstance(exc, AttributeError):
            reason = "字段类型或 JSON 结构不符合约定"
        elif msg in (
            "未知画像分类",
            "缺少 entity_context",
            "重复的来源编号",
            "portrait_data 必须是 JSON 对象",
            "无法识别的 feed.type",
            "无效的同步用户或租户",
            "业务用户尚未接入，请先同步来源数据",
            "过时任务禁止发布",
            "空的来源时间",
            "来源已变更",
            "加工期间源发生变化",
            "观察索引缺失，需完整对账",
            "画像未发布或已失效，请先同步",
            "缺少来源记录 ID",
            "来源已存在，未找到待同步版本",
        ):
            reason = msg
    if isinstance(exc, ModelOutputError):
        info[0] = "画像模型输出"
        reason = str(exc)
    if not reason:
        reason = (
            "连接或执行超时"
            if "timeout" in type(exc).__name__.lower()
            else "请检查该步骤的输入和依赖"
        )
    info.append(reason)
    frames = traceback.extract_tb(exc.__traceback__)
    locations = [
        f"{Path(f.filename).name}:{f.lineno} {f.name}"
        for f in frames
        if "personainsight" in f.filename or debug or f is frames[-1]
    ]
    return " · ".join(info + [" ← ".join(locations[-12 if debug else -3 :])]).rstrip(
        " ·"
    )[:1600]


class Issues:
    def __init__(self, report=None, debug=False):
        self.report = report
        self.debug = debug
        self.count = 0
        self.samples = []

    def skip(self, table, uid, key, exc):
        self.count += 1
        message = diagnostic(exc, f"{table} uid={uid} {key}", self.debug)
        if len(self.samples) < 10:
            self.samples.append(message)
        if self.report:
            self.report("跳过 " + message)

    def result(self, result):
        if not self.count:
            return result
        state = result["state"]
        if state == "succeeded":
            state = "partial"
        return {
            **result,
            "state": state,
            "skipped": self.count,
            "issues": self.samples,
            "error": (
                result.get("error") or f"跳过 {self.count} 条异常来源，修复后重试"
            ),
        }
