"""Bounded JSON previews at the service HTTP boundary only."""

import json
import re

from starlette.datastructures import Headers

MAX_BYTES = 256 * 1024
MAX_CHARS = 16384
SENSITIVE = re.compile(
    r"password|passwd|secret|token|apikey|authorization|cookie|credential|privatekey|accesskey|signature|密钥|密码|令牌|^key$"
)
CREDENTIAL = re.compile(r"(?i)\b(?:bearer\s+|sk-)[a-z0-9._~+/=-]+")
ROUTES = re.compile(
    r"/(?:search|memories(?:/[^/]+(?:/history)?)?|entities(?:/[^/]+/[^/]+)?|"
    r"site/(?:profile|sources|index/(?:documents|page|dashboard|purge)|"
    r"console/(?:records|overview|options|users|profile-summary|profile-executions)))"
)


def eligible(request):
    if not ROUTES.fullmatch(request.url.path):
        return False
    if request.url.path == "/site/console/records":
        return not {"requests", "messages"}.intersection(
            request.query_params.getlist("view")
        )
    return True


def redact(value):
    if isinstance(value, dict):
        return {
            k: "[已脱敏]"
            if SENSITIVE.search(re.sub(r"[\W_]", "", k.lower()))
            else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return CREDENTIAL.sub("[已脱敏]", value)
    return value


def preview(value):
    text = json.dumps(redact(value), ensure_ascii=False, indent=2, allow_nan=False)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n…（内容已截断）"


class Body:
    def __init__(self):
        self.data = bytearray()
        self.oversize = False

    def add(self, chunk):
        if len(self.data) + len(chunk) > MAX_BYTES:
            self.oversize = True
            self.data.clear()
        elif not self.oversize:
            self.data.extend(chunk)

    def parse(self, content_type):
        if self.oversize:
            return "正文超过 256 KiB，未采集"
        if not self.data:
            return "无正文"
        mime = content_type.partition(";")[0].strip().lower()
        if mime != "application/json" and not mime.endswith("+json"):
            return "非 JSON 正文，未采集"
        try:
            return json.loads(self.data)
        except (ValueError, RecursionError):
            return "JSON 无法解析，未采集"


class Capture:
    def __init__(self):
        self.input = Body()
        self.output = Body()
        self.content_type = ""

    def receive(self, message):
        if message["type"] == "http.request":
            self.input.add(message.get("body", b""))

    def send(self, message):
        if message["type"] == "http.response.start":
            self.content_type = Headers(raw=message.get("headers", [])).get(
                "content-type", ""
            )
        elif message["type"] == "http.response.body":
            self.output.add(message.get("body", b""))

    def previews(self, request):
        params = request.query_params
        data = {}
        if params:
            query = {}
            for key, value in params.multi_items():
                query.setdefault(key, []).append(value)
            data["query"] = {
                k: vs[0] if len(vs) == 1 else vs for k, vs in query.items()
            }
        if self.input.data or self.input.oversize:
            data["body"] = self.input.parse(request.headers.get("content-type", ""))
        return preview(data), preview(self.output.parse(self.content_type))
