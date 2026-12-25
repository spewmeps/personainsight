# 工具清单

由 `make tools-docs` 从注册表生成。使用 MCP 的 tools/list 或 HTTP 的 GET /api/v1/tools 查看当前令牌的完整 JSON Schema。
调用时使用 POST /api/v1/tools/{name}，请求体为参数对象。无参数时传 `{}`。星号表示必填参数。

| 工具 | 权限 | 参数 | 用途 |
|---|---|---|---|
| `search_memories` | 只读 | `query`＊、`filters`＊、`top_k`、`start`、`end`、`temporal_mode`、`half_life_days`、`time_weight`、`min_score`、`behavior_weights`、`sort_by`、`fields`、`expand_sources` | min_score 过滤原始分数，behavior_weights 按行为加权，popularity 按本人文章互动次数排序。fields 选择字段，expand_sources 展开来源。按语义和可选时间范围检索。semantic 原排序，balanced 综合，recent 近期优先。 |
| `query_user_data` | 只读 | `filters`＊、`start`、`end`、`limit`、`cursor`、`group_by`、`periods`、`fields`、`expand_sources` | 按元数据精确查询、统计或分页列出记忆。fact 可用 group_by=day/week/topic，periods 比较多个左闭右开时间段，limit=0 只统计。filters 支持 OR、IN、NOT。fields 选择字段，expand_sources 展开来源。 |
| `search_facts` | 只读 | `query`＊、`limit` | 根据语义查询已发布的事实及其证据。 |
| `get_context` | 只读 | `query`＊、`limit` | 返回同一发布版本的画像和相关有效记忆。 |
| `get_recent_activities` | 只读 | `days`、`limit` | 查询最近几个自然日内的事实，含今天。 |
| `get_memory` | 只读 | `memory_id`＊ | 按发布后的 memory_id 获取一条记忆，核验归属、版本与来源。 |
| `list_memories` | 只读 | `limit`、`cursor` | 分页列出当前有效记忆。 |
| `get_profile` | 只读 | 无 | 获取已发布的用户画像及证据编号。 |
| `get_preferences` | 只读 | 无 | 读取已发布的用户偏好及证据编号。 |
| `get_user_summary` | 只读 | 无 | 按画像字段返回简短摘要，不包含证据明细。 |
| `add_memory` | 显式授权写入 | `message`＊ | 新增明确授权的本人消息，返回来源编号与版本，后台异步加工。 |
| `update_memory` | 显式授权写入 | `message`＊、`version`＊ | 按原会话和消息编号替换授权消息，version 为下一版本号。 |
| `delete_memory` | 显式授权写入 | `document_id`＊、`version`＊ | 按 add_memory 返回的 chat 来源编号撤回消息，version 为下一版本号。 |
| `submit_feedback` | 显式授权写入 | `topic`＊ | 纠正兴趣偏好，屏蔽当前用户可见的指定主题。 |
