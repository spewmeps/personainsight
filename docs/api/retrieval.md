# 2012 网站的记忆检索工具

两个工具都绑定当前用户、租户和数据集。Agent 不能指定其他用户或修改站点参考时间。日期采用北京时间，包含 start，排除 end。查历史时可省略 status，查看当前认知时可传 active。

## 按记忆 ID 核实单条证据

将检索结果中的 `memory_id` 放入 `query_user_data` 的 `filters.memory_id`。支持简单属性过滤、字段选择和展开来源，不能与日期范围、游标、组合过滤、语义搜索或统计混用。只查当前主体的发布版本，未找到时返回空列表。示例命令为 `./example/run_demo.sh memories --tool-mode mcp --uid 815741061 --memory-id <ID>`。

Context Agent 只能调用两个查询工具。身份由入口根据令牌或机机请求头绑定，工具参数不接受工号。近期兴趣默认核实含今天的最近 7 个自然日，明确天数时按请求计算。综合画像问题首轮并行查询画像、事实、记忆和观察，单字段问题优先精确查询。每个问题最多调用两次规划模型、执行两轮站内检索。默认首轮最多 4 项，第二轮最多 2 项，总计最多 6 项。重复查询复用已有证据。翻页也占用预算，明细未取全时会注明。

## 一次查询最近三个月的每周浏览量

以下查询使用张三扩展集的固定演示窗口。调用 `query_user_data` 时传入以下参数。

```json
{
  "filters": {"knowledge_level":"fact", "source_type":"view"},
  "start":"2026-09-22", "end":"2026-12-22",
  "group_by":"week", "limit":0
}
```

openGauss 在一条聚合 SQL 内计算全区间的次数和去重篇数、各组的次数和去重篇数。每个自然周从周一开始，`key` 是周一的日期，`from_inclusive` 和 `through_inclusive` 为与查询范围相交后的实际起止日。上例的 14 个自然周共 103 次浏览，涉及 79 篇不同文章。相同文章跨周出现时，每周各计一次，全区间只计一次。

| 统计范围（含首尾） | 浏览次数 count | 去重篇数 articles |
|---|---:|---:|
| 12 月 1 日至 6 日 | 6 | 5 |
| 12 月 7 日至 13 日 | 12 | 9 |
| 12 月 14 日至 20 日 | 11 | 11 |
| 12 月 21 日 | 3 | 3 |
| 12 月 1 日至 21 日整体 | 32 | 26 |

上表使用单独的 12 月 1 日至 21 日窗口。首周从周二开始，11 月 30 日不计入。执行以下命令可直接复算，无需调用语言模型或嵌入模型。

```bash
./scripts/run_example.sh memories --dataset extended --knowledge-level fact --source-type view \
  --start 2026-12-01 --end 2026-12-22 --group-by week --stats-only --include-history
```

## 精确查询与多时间段对比

`query_user_data` 的 filters 必填。默认 limit 为 10，明细每页 1 至 20 条，下一页原样传 cursor，保持筛选条件不变。统计覆盖匹配全集，翻页不改变统计。以下选项用于显式指定 `knowledge_level=fact` 的查询。

| 参数 | 用法 |
|---|---|
| limit=0 | 仅返回统计，items 为空 |
| group_by | 可选 day、week、topic。结果在 groups 中，每组包含 key、count、articles。缺少主题或日期的记录用 null 单列。给定完整起止日期时，空日和空周补零 |
| periods | 1 至 12 个含 start、end 的对象。与顶层日期和 event_date 互斥。各段按输入顺序返回，可同时分组。重叠部分在每段独立统计，顶层总数及明细按并集计算 |
| articles | 按 article_id 去重。没有文章编号的事实只增加 count |

每个有界日、周分组窗口最多 3,660 天，一次最多返回 4,000 组。CLI 对应 `--periods` 接收 JSON 数组。比较两个时间段内不同主题的浏览和收藏，并排除一篇文章的示例：

```json
{
  "filters": {
    "knowledge_level":"fact",
    "IN":{"source_type":["view","favorite"]},
    "NOT":{"article_id":"A06"}
  },
  "periods":[
    {"start":"2026-11-01","end":"2026-12-01"},
    {"start":"2026-12-01","end":"2026-12-22"}
  ],
  "group_by":"topic", "limit":0
}
```

## 两个工具共用的条件和证据

普通字段之间取交集。支持 knowledge_level、source_type、source_name、source_code、document_id、article_id、topic、observation_direction、model_key、profile_type 和 status。单日 event_date 只允许放在 filters 顶层，不能与日期范围同时使用。

- `OR` 接受最多 16 个条件对象，任一对象匹配即可。对象内部所有字段均须匹配。
- `IN` 接受字段到候选值列表的映射，每个字段最多 50 个字符串。同一字段任选其一，各字段同时匹配。
- `NOT` 排除完整匹配该对象的记录。三个操作符可同时使用，与普通条件取交集，不支持递归嵌套。CLI 可用 `--logic` 传组合条件 JSON。
- `fields` 选择明细字段，统计、游标和版本独立返回。未指定时保留原有结构。可用字段见 [OutputField](../../personainsight-api/src/personainsight/models/retrieval.py)。没有对应元数据的字段会省略。
- `expand_sources` 默认关闭。开启后以引用编号为键，在 sources 中展开这条记录的可见来源。若指定 fields，需同时选中 sources。展开前校验主体、已发布记录和证据可见性，返回前再次检查发布版本。仅允许画像摘要的 Agent 轮次禁止展开。来源可能包含授权消息正文，按需开启。

例如按两种不同的条件查找事实，并取回原文：

```json
{
  "filters":{"knowledge_level":"fact","OR":[
    {"article_id":"A06","source_type":"view"},
    {"topic":"推理优化","source_type":"favorite"}
  ]},
  "fields":["document_id","refs","sources"], "expand_sources":true, "limit":3
}
```

## 语义相关性与热度

`search_memories` 需要 query 和 filters。top_k 默认 5，范围 1 至 20。向量和 BM25 检索应用相同的组合过滤与日期边界。可选参数如下。

| 参数 | 行为 |
|---|---|
| min_score | 0 至 1，默认 0。在时间和行为加权前过滤 Mem0 原始综合分，保留大于等于阈值的候选 |
| temporal_mode | semantic 默认不衰减，balanced 默认权重 0.3、半衰期 14 天，recent 默认 0.7、7 天。可用 time_weight、half_life_days 调整后两种模式 |
| behavior_weights | 按 source_type 指定 0 至 10 的乘数，未指定为 1。最终分为原始分 × 时间乘数 × 行为乘数，可超过 1 |
| sort_by | relevance 默认按相关性，popularity 按当前用户在指定条件和时间内对该文章的事实记录数降序，同热度按最终分降序。无文章关联时热度为 0 |

```json
{
  "query":"大模型推理优化",
  "filters":{"knowledge_level":"fact","IN":{"source_type":["view","favorite"]}},
  "min_score":0.2, "temporal_mode":"balanced",
  "behavior_weights":{"favorite":1.5,"view":1},
  "sort_by":"popularity", "top_k":5,
  "fields":["article_id","title_at_event","score","popularity","temporal"]
}
```

热度取本人的匹配行为，不涉及其他用户。结果按记忆返回，同一篇文章可能出现多次。时间、行为或热度重排最多覆盖 Mem0 前 2,000 个候选。原始分见 temporal.base_score，行为乘数见 temporal.behavior_weight。CLI 可用 `--min-score`、`--behavior-weights`、`--sort-by`、`--fields` 和 `--expand-sources`。语义候选数量不能用于精确统计。

[联调测试](../../tests/evaluation/test_retrieval.py) 需要已启动的服务和已发布的张三扩展集，语义案例会真实调用嵌入服务。运行 `.venv/bin/python -m tests.evaluation.test_retrieval` 可复查分组、过滤、分页、权限、证据和排序。
