"""Normalize article snapshots without copying article bodies or exposure lists."""

import json
import re

from personainsight.core.config import encode

LABELS = {
    "文章标题": "title",
    "标题": "title",
    "原文": "url",
    "原文url": "url",
    "原文 url": "url",
    "原文链接": "url",
    "url": "url",
    "文章链接": "url",
    "文章摘要": "summary",
    "摘要": "summary",
    "技术要素": "technical_elements",
    "文章技术要素": "technical_elements",
    "作者": "author",
    "文章作者": "author",
    "文章所属栏目": "column",
    "所属栏目": "column",
    "栏目": "column",
    "文章类型": "format",
}
FIELDS = (
    "title",
    "url",
    "summary",
    "author",
    "authors",
    "column",
    "technical_elements",
    "topics",
    "format",
)
ALIASES = {
    "title_at_event": "title",
    "excerpt": "summary",
    "original_url": "url",
    "article_url": "url",
    "column_name": "column",
    "article_column": "column",
    "section_name": "column",
    "originalUrl": "url",
    "technicalElements": "technical_elements",
}
LABEL = re.compile(r"(?im)^[ \t]*(" + "|".join(LABELS) + r")[ \t]*[:：][ \t]*")
URL = re.compile(r"https?://[^\s)）]+")
ARTICLE_CODES = {"browse", "favorite", "like", "share", "publish"}


def parse_context(context):
    if context.lstrip().startswith("{"):
        try:
            obj = json.loads(context)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            return {
                LABELS.get(k.lower(), ALIASES.get(k, k)): v
                for k, v in obj.items()
                if v and (k in FIELDS or k in ALIASES or k.lower() in LABELS)
            }
    matches = list(LABEL.finditer(context))
    data = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(context)
        value = context[match.end() : end].strip()
        if value:
            data[LABELS[match[1].lower()]] = value
    head = context[: matches[0].start()] if matches else context
    title, sep, detail = head.strip().partition("｜")
    if url := URL.search(title):
        data.setdefault("url", url[0])
        title = title.replace(url[0], "").rstrip("(（)） ")
    if title:
        data.setdefault(
            "title", re.sub(r"^(浏览|收藏|分享|点赞|发布)了?[:：]\s*", "", title)
        )
    if sep and detail:
        data.setdefault("summary", detail)
    return data


def article_fields(row, catalog, blocked):
    context = row.get("entity_context") or ""
    data = parse_context(context)
    for src in (row, catalog):
        for key in (*FIELDS, *ALIASES):
            value = src.get(key)
            if not value or value == context or blocked(encode(value)):
                continue
            canonical = ALIASES.get(key, key)
            # The catalog's default case/overview is synthetic, not an observed format.
            if src is catalog and key == "format" and value in ("case", "overview"):
                continue
            if canonical == "title" and isinstance(value, str) and LABEL.search(value):
                continue
            data.setdefault(canonical, value)
    return {k: v for k, v in data.items() if not blocked(encode(v))}


def shared_records(rows, numbered):
    """Use one article reference for matching snapshots. Keep conflicting versions separate."""
    records, articles, seen = {}, {}, {}
    for index, key in numbered.items():
        row = rows[key].copy()
        article = row.pop("article", None)
        if article:
            identity = (
                row.get("article_id") or article.get("url") or key,
                encode(article),
            )
            ref = seen.setdefault(identity, f"A{len(seen) + 1}")
            articles[ref] = article
            row["article_ref"] = ref
        records[index] = row
    return records, articles
