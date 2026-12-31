# 用户画像与行为源表写入规范（方案二）

适用对象：源系统开发、同步服务开发和联调测试人员。沿用现有两张表，不增加列。画像写入 `portrait_data`（JSONB 对象）；行为写入 `entity_context`（序列化一次的 JSON 对象文本）。

> **上线前提**：本文是目标对接规范。已上线的写入方请遵循[现行同步约定](spark-source.md)。当前 [Worker 的 feed_row](../../personainsight-api/src/personainsight/workers/spark.py) 按行为类型解析文本或 JSON，行为时间取 `update_time`。先部署兼容新旧格式的解析逻辑并完成联调，再切换上游。直接写入 JSON 文本虽可能入库，但不会自动产生主题、内容类型等统计字段。

下表“字段约束”依据[源表 DDL](../../db/external/spark.sql)；“对接要求”是本方案约定，可能比数据库更严格。示例均为虚构数据。时间统一使用带时区的 ISO 8601 字符串，示例日期仅展示格式。

## 1. 用户画像表

**表名：`spark.spark_ai_assistant_user_portrait`**。每个用户一行。更新时提交完整快照，不能只提交变化的分类；省略原有条目会撤回对应记录。

| 字段名 | 类型 | 字段约束（数据库） | 对接要求 | 格式示例 | 备注 |
|---|---|---|---|---|---|
| uid | bigint | 主键，非空、唯一 | 必填，不可变 | `100001` | 与行为表 uid 一致 |
| w3id | varchar | NOT NULL | 必填 | `demo100001` | 用户账号，不用昵称替代 |
| name | varchar | NOT NULL | 必填 | `示例用户` | 姓名以此列为准，不写入 identity.name |
| portrait_data | jsonb | 可空 | 正常记录必填，顶层为对象 | `{"关注的技术要素":["昇腾"]}` | 无分类数据时传 `{}`，不要传数组或双重编码字符串 |
| is_flash | smallint | 可空，默认 0，限 0/1 | 写入方置 0 | `0` | 0 待同步，1 已同步 |
| del_flag | smallint | 可空，默认 0，限 0/1 | 必填或用默认值 | `0` | 1 撤回该用户扩展数据，包括行为；不物理删除源行 |
| update_time | varchar(255) | 可空，默认当前时间转文本 | 必须有值 | `2026-12-24T11:05:00+08:00` | 快照修改时间，不是所有条目的发生时间 |
| last_login_time | varchar(255) | 可空 | 选填 | `1798070400000` | 建议写 Unix 毫秒字符串，兼容 10 位秒和 ISO 8601 日期时间，无登录记录留 NULL |

### 1.1 portrait_data 字段

分类按需提供，键名区分大小写，不加 `categories` 包装。不要增加未约定的顶层分类，未知分类会使该行画像转换失败。除特别说明外，各分类值为对象数组，下表展示单个数组元素。

- 普通数组元素统一带 `record_id`（非空字符串，同一用户下唯一且稳定）和 `occurred_at`（真实发生时间）。下表为简洁省略这两个公共字段，完整写法见 1.2。
- `messages` 使用 `session_id` 和 `message_id` 联合标识，不需要另传 `record_id`；必须提供 `occurred_at`。
- 表内列出的业务字段用于对应规则，未掌握的证据不要编造。仅有名称的记录不能替代评审、职责或成果证明。

| 字段名 | 字段约束（方案二） | 格式示例 | 备注 |
|---|---|---|---|
| identity | 对象，属性均为字符串，按实际提供 | `{"department":"架构部","role":"工程师","verified_role":"平台技术负责人"}` | 认证角色须有正式依据 |
| 所在部门 | 字符串 | `"架构部"` | 与 identity.department 同时出现时以此为准 |
| 关注的学术领域 | subfield 非空字符串 | `{"subfield":"深度学习"}` | 明确关注，不填推测兴趣 |
| 关注的技术要素 | topic 非空字符串 | `{"topic":"昇腾"}` | 与其他来源的主题命名保持一致 |
| 搜索 | query、topic 均为非空字符串 | `{"query":"vLLM部署方法","topic":"vLLM"}` | query 是原始搜索词，统计按 topic 聚合 |
| 擅长领域 | skill、level、project、reviewer、evidence 为字符串 | `{"skill":"推理优化","level":"高级","project":"推理平台","reviewer":"评审组","evidence":"通过性能专项评审"}` | 能力评审需要评审人和依据，项目经验还需要项目名 |
| 接口专家领域 | domain、requester、request、response 为字符串；关联任务时带 task_id | `{"domain":"推理","requester":"平台组","request":"延迟优化咨询","response":"提供批处理方案"}` | 区分咨询方、问题与答复 |
| 技术要素Owner | element、scope 为非空字符串 | `{"element":"推理引擎","scope":"架构设计"}` | 技术要素及职责范围 |
| 加入的会战/突击队 | team、role、action 为非空字符串 | `{"team":"性能突击队","role":"成员","action":"性能验证"}` | 团队、角色及实际参与行为 |
| 订阅品牌/技术方向 | brand 或 direction 非空字符串 | `{"brand":"模型推理"}` | 持续关注，直到退订。兼容旧键 `订阅品牌` |
| messages | 会话和消息 ID 为字符串；role 固定 user，consent 必须为布尔值 true，content 非空 | `{"session_id":"S1","message_id":"M1","role":"user","consent":true,"content":"以后优先给代码","occurred_at":"2026-12-24T10:00:00+08:00"}` | 仅传已授权的用户原话；long_term_preference 为可选布尔值，仅明确长期偏好才标 true |

### 1.2 完整快照示例

以下是一个只有基本资料、技术关注和搜索记录的用户的完整快照。不要用此示例覆盖其他用户的现有数据。

```json
{
  "identity": {"role": "工程师"},
  "所在部门": "架构部",
  "关注的技术要素": [
    {"record_id": "F001", "topic": "昇腾", "occurred_at": "2026-12-01T09:00:00+08:00"}
  ],
  "搜索": [
    {"record_id": "Q001", "query": "vLLM部署方法", "topic": "vLLM", "occurred_at": "2026-12-23T10:00:00+08:00"},
    {"record_id": "Q002", "query": "vLLM吞吐量优化", "topic": "vLLM", "occurred_at": "2026-12-24T10:00:00+08:00"}
  ]
}
```

## 2. 用户行为表

**表名：`spark.spark_ai_assistant_user_portrait_feed`**。每次行为一行。同一用户两次浏览同一篇文章，使用不同的 id、相同的 uni_entity_id。修正同一行为时保留原 id 和实际发生时间。

| 字段名 | 类型 | 字段约束（数据库） | 对接要求 | 格式示例 | 备注 |
|---|---|---|---|---|---|
| id | bigint | 主键，非空、全表唯一 | 必填，业务使用正数，不可变 | `90000101` | 行为 ID；负数保留给迁移样本 |
| uid | bigint | NOT NULL | 必填，不可变 | `100001` | 逻辑关联画像表 uid，DDL 未声明外键 |
| update_time | varchar(255) | 可空，默认当前时间转文本 | 必须有值 | `2026-12-24T11:05:00+08:00` | 行为行最后修改时间 |
| is_flash | smallint | 可空，默认 0，限 0/1 | 写入方置 0 | `0` | 处理成功后由同步服务置 1 |
| del_flag | smallint | 可空，默认 0，限 0/1 | 必填或用默认值 | `0` | 1 仅撤回本条行为 |
| type | smallint | 可空，非空时范围 1～12 | 正常记录必填 | `1` | 决定 JSON 字段，见 2.1 |
| uni_entity_id | varchar(255) | 可空，最多 255 字符 | 正常记录必填，稳定非空字符串 | `ARTICLE_001` | 文章、任务、项目等业务实体 ID，不是行为 ID |
| source_id | varchar(255) | 可空，最多 255 字符 | 选填 | `SRC_001` | 本机迁移扩展列，外部表没有此列时直接省略 |
| entity_context | varchar(255) | 可空，最多 255 字符 | 正常记录必填，单个 JSON 对象文本 | `{"title":"推理优化","topic":"vLLM","occurred_at":"2026-12-23T10:00:00+08:00"}` | 示例仅说明编码方式，各类型完整字段见下表 |

### 2.1 entity_context 按 type 写入

每行示例均为可直接存储的字段文本。公共必填字段 `occurred_at` 表示真实发生时间。其他字段均为字符串；“必填”指本方案对接要求，不是数据库 CHECK 约束。

| type / 行为 | 字段约束（除 occurred_at 外） | 格式示例 | 备注 |
|---|---|---|---|
| 1 浏览 | 必填 title、field、topic、format；summary 可选 | `{"title":"推理优化","field":"人工智能","topic":"vLLM","format":"技术实践","summary":"批处理优化方法","occurred_at":"2026-12-23T10:00:00+08:00"}` | 支撑主题、阅读和内容类型统计 |
| 2 评论 | 必填 title、content；field、topic 可选 | `{"title":"推理优化","content":"支持多卡吗？","occurred_at":"2026-12-23T10:01:00+08:00"}` | content 仅为评论，不是正文 |
| 3 收藏 | 必填 title、field、topic；format 可选 | `{"title":"推理优化","field":"人工智能","topic":"vLLM","occurred_at":"2026-12-23T10:02:00+08:00"}` | 与浏览使用相同实体 ID 和主题 |
| 4 点赞 | 必填 title；field、topic、format 可选 | `{"title":"推理优化","topic":"vLLM","occurred_at":"2026-12-23T10:03:00+08:00"}` | 点赞不能替代收藏 |
| 5 发布 | 必填 title；summary、field、topic、format 可选 | `{"title":"推理优化","summary":"批处理优化方法","topic":"vLLM","occurred_at":"2026-12-23T09:00:00+08:00"}` | 允许后补已有摘要 |
| 6 分享 | 必填 title；field、topic、format 可选 | `{"title":"推理优化","topic":"vLLM","occurred_at":"2026-12-23T10:04:00+08:00"}` | 分享不是明确长期偏好 |
| 7 火花奖 | 必填 subject、participation；按实提供 challenge、plan、detail、outcome | `{"subject":"推理平台","challenge":"吞吐不足","plan":"调度优化","detail":"完成验证","participation":"核心成员","outcome":"入围","occurred_at":"2026-12-20T09:00:00+08:00"}` | 入围不能写成获奖 |
| 8 难题揭榜 | 必填 task_id、project、topic、challenge、contribution、status；plan 可选 | `{"task_id":"T01","project":"推理平台","topic":"vLLM","challenge":"延迟过高","plan":"调度优化","contribution":"性能分析","status":"联合攻关","occurred_at":"2026-12-20T09:00:00+08:00"}` | task_id 与任务实体 ID 一致；每个任务单独记录 |
| 9 根技术领军/成员 | 必填 root、role、activity、contribution | `{"root":"推理引擎","role":"成员","activity":"性能优化","contribution":"完成调度验证","occurred_at":"2026-12-20T09:00:00+08:00"}` | 区分职务与实际贡献 |
| 10 技术货架负责人 | 必填 shelf、asset、maintainer | `{"shelf":"推理组件货架","asset":"调度组件","maintainer":"组件负责人","occurred_at":"2026-12-20T09:00:00+08:00"}` | 分别为货架、资产和维护职责 |
| 11 创新先锋 | 必填 subject、participation；按实提供 detail、outcome | `{"subject":"推理优化项目","detail":"完成引擎改造","participation":"项目成员","outcome":"候选","occurred_at":"2026-12-20T09:00:00+08:00"}` | 未公布结果时省略 outcome |
| 12 报名 | activity 活动名称 | `{"activity":"推理研讨会"}` | 仅说明对该活动感兴趣 |

### 2.2 编码与长度

1. 上游将对象序列化一次，使用紧凑 JSON、双引号、原始中文字符；通过参数化 SQL 绑定为字符串。不要再给整个对象套一层双引号。
2. 按最终存储文本校验 `char_length(entity_context) <= 255`，包括键名、标点及转义字符。超长时先精简可选摘要；仍超长则退回处理，不截断 JSON、不拆成多条虚假行为。
3. 不传文章正文。缺少关键证据时不得虚构字段或用“未知”凑齐统计条件。主题和内容类型使用统一词表，如 `vLLM`、`技术实践`。

### 2.3 写入示例（新解析器上线后）

```sql
INSERT INTO spark.spark_ai_assistant_user_portrait_feed
    (id, uid, type, uni_entity_id, entity_context, update_time, is_flash, del_flag)
VALUES
    (90000101, 100001, 1, 'ARTICLE_001',
     '{"title":"推理优化","field":"人工智能","topic":"vLLM","format":"技术实践","occurred_at":"2026-12-23T10:00:00+08:00"}',
     '2026-12-24T11:05:00+08:00', 0, 0);
```

## 3. 同步与联调验收

- **变更与删除**：新增、修改、恢复和软删除时维护 update_time 并置 is_flash=0。软删除置 del_flag=1，恢复置 0。外部库没有触发器时必须由写入方维护。不要物理删除。is_flash=1 表示已处理，不代表一定生成了观察或画像。
- **兼容解析**：新解析器按 type 白名单读取 JSON，禁止覆盖行级 uid、id、type。将浏览等行为的 title 映射为 title_at_event，浏览 summary 映射为 excerpt，发布保留 title、summary。主题、内容类型和贡献等字段须进入规则读取的结构化记录，不能只保留原文。旧文本继续按原规则处理；疑似 JSON 但格式错误时记录异常，不当成普通标题。
- **时间验证**：新格式使用 occurred_at 计算业务日期，旧格式回退至 update_time。补摘要后历史浏览日期不能改变。
- **规则验证**：使用窗口内的有效记录测试。近 14 天同一 topic 两次搜索可触发技术关注点；近 30 天同主题至少两个不同日期浏览且有收藏，才满足推测兴趣的行为门槛；同一 format 至少三篇不同文章且跨两个日期，才满足内容偏好门槛。测试推测兴趣时选未明确关注的主题。
- **状态验证**：难题揭榜的进行中状态为“已揭榜”“方案复核”“联合攻关”“待验收”。结束任务不作为当前目标；成果规则需要真实 participation 和 outcome。

规则依据：[来源及有效期](../../config/memory/sources.yaml)、[观察阈值](../../config/memory/observations.yaml)、[观察计算](../../personainsight-api/src/personainsight/engine/observations.py)、[兴趣计算](../../personainsight-api/src/personainsight/engine/profiles.py)。
