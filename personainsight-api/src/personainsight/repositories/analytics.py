"""Parameterized openGauss predicates and grouped event counts."""

from datetime import date, timedelta

from personainsight.repositories.db_driver import json_param


def predicates(logic, periods=None):
    terms, args = [], []
    if logic:
        if logic.OR:
            terms.append(
                "(" + " OR ".join(["payload @> %s::jsonb"] * len(logic.OR)) + ")"
            )
            args.extend(json_param(m.model_dump(exclude_none=True)) for m in logic.OR)
        if logic.NOT:
            terms.append("NOT (payload @> %s::jsonb)")
            args.append(json_param(logic.NOT.model_dump(exclude_none=True)))
        for k, values in (logic.IN or {}).items():
            terms.append("(payload->>%s) IN %s")
            args.extend([k, tuple(values)])
    if periods:
        terms.append(
            "(" + " OR ".join(["(day_key >= %s AND day_key < %s)"] * len(periods)) + ")"
        )
        for period in periods:
            args.extend([int(d.strftime("%Y%m%d")) for d in (period.start, period.end)])
    return "".join(" AND " + term for term in terms), args


def buckets(rows, group, start, end):
    counts = {key: (events, articles) for key, events, articles in rows}
    if group in ("day", "week") and start and end:
        if (end - start).days > 3660:
            raise ValueError("日期分组范围最多 3660 天")
        current = start if group == "day" else start - timedelta(days=start.weekday())
        while current < end:
            counts.setdefault(current.isoformat(), (0, 0))
            current += timedelta(days=1 if group == "day" else 7)
    results = []
    for key in sorted(counts, key=lambda k: (k is None, k)):
        n, distinct = counts[key]
        entry = {"key": key, "count": n, "articles": distinct}
        if key and group in ("day", "week"):
            day = date.fromisoformat(key)
            entry["from_inclusive"] = max(day, start or day)
            entry["through_inclusive"] = min(
                day + timedelta(days=6 if group == "week" else 0),
                end - timedelta(days=1) if end else date.max,
            )
        results.append(entry)
    return results


def aggregate(cur, table, where, args, group, periods, start, end):
    # Bounds may overlap. Each period gets its own distinct count, while the
    # outer page counts the union just once in the same repeatable-read snapshot.
    day = "to_date(day_key::text,'YYYYMMDD')"
    key = {
        "day": f"to_char({day},'YYYY-MM-DD')",
        "week": f"to_char(date_trunc('week',{day}),'YYYY-MM-DD')",
        "topic": "payload->>'topic'",
        None: "NULL::text",
    }[group]
    windows = [(p.start, p.end) for p in periods] if periods else [(start, end)]
    queries = ["SELECT -1,0,NULL::text,count(*),count(distinct article) FROM matched"]
    params = list(args)
    for i, (lo, hi) in enumerate(windows):
        clause = ""
        if periods:
            clause = " WHERE day_key >= %s AND day_key < %s"
            params.extend(int(d.strftime("%Y%m%d")) for d in (lo, hi))
        base = f"count(*),count(distinct article) FROM matched{clause}"
        if periods:
            queries.append(f"SELECT {i},0,NULL::text,{base}")
        if group:
            if periods:
                params.extend(int(d.strftime("%Y%m%d")) for d in (lo, hi))
            queries.append(f"SELECT {i},1,bucket,{base} GROUP BY bucket")
    cur.execute(
        f"""WITH matched AS (SELECT day_key, payload->>'article_id' AS article,
        {key} AS bucket FROM {table} WHERE {where}) """
        + " UNION ALL ".join(queries),
        params,
    )
    groups = [[] for _ in windows]
    results = [{"start": a, "end": b} for a, b in windows]
    for i, detail, label, n, articles in cur:
        if i == -1:
            total, distinct = n, articles
        elif detail:
            groups[i].append((label, n, articles))
        else:
            results[i].update(count=n, articles=articles)
    if group:
        for result, rows, (lo, hi) in zip(results, groups, windows, strict=True):
            result["groups"] = buckets(rows, group, lo, hi)
    if sum(len(r.get("groups", [])) for r in results) > 4000:
        raise ValueError("分组数量过多，请缩小查询范围")
    report = {"group_by": group} if group else {}
    if periods:
        report["periods"] = results
    else:
        report["groups"] = results[0]["groups"]
    return total, distinct, report
