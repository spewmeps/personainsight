# Mem0 Demo 架构与数据流

[总体设计](../design/demo-design.md) · [场景](../development/demo-cases.md) · [测试](../development/test-cases.md) · [生产扩展](production-architecture.md)

## 数据从导入到发布

![站点数据从导入到记忆发布](../assets/storage-flow.svg)

[查看高清 PNG](../assets/storage-flow.png) · [查看矢量图](../assets/storage-flow.svg)

以张三扩展集的 `event:E009` 为例，用户在 2026 年 12 月 21 日收藏文章 A06。spark_persona_core_source_record 保存来源记录，向量表中的事实保存可检索文本和状态。结合 3 个浏览日与 3 篇收藏文章，系统生成了 vLLM 技术兴趣观察，并在兴趣画像中标记为“可能关注”。这条收藏没有生成明确关注记忆。可用 `./scripts/run_example.sh document event:E009 --dataset extended` 回查原文。

导入和发布分开执行。单独运行 `events` 或 `message` 只提交来源。整套服务默认启动单进程 `worker-all`，由 [personainsight-api/src/personainsight/workers](../../personainsight-api/src/personainsight/workers) 管理主体并发、摘要优先级与批写上限，也可用 `sync` 立即处理。来源变化使旧清单失效，读取会被拒绝，直至新版本发布。业务发布与向量写入各自提交，发布前需再对账。普通 `ask` 不自动写入本轮对话。

## 当前单机实现

运行入口为 [python -m example](../../example/__main__.py)，命令分发见 [cli.py](../../example/cli.py)。以下列出的差异以代码为准，后面的第 1–5 节保留原始目标设计供逐项对照。

| 组件 | 已实现与限制 |
|---|---|
| [站点存储](../../personainsight-api/src/personainsight/repositories/local.py) | 演示源为随项目提供的 JSON。openGauss 持久保存按用户隔离的原文、策略、变更标记和发布结果。事件和授权消息可增量导入。没有生产组织、登录、ACL 服务或第三方业务数据直连 |
| [后台加工](../../personainsight-api/src/personainsight/services/site.py) | openGauss 会话锁按主体串行。源变更与待加工标记同事务，Worker 按快照查增量，失败分别等待 5、30、120 秒。手动 sync 也会读取真实向量清单对账。可选[画像调度器](../deployment/profile-scheduling.md)支持 Agent 提权和分时调度。跨机租约与共享限额见[架构演进](production-architecture.md#4-架构演进) |
| [记忆服务](../../personainsight-api/src/personainsight/providers/memory/mem0/client.py) | 通过带 API Key 的 HTTP 请求访问复用官方 Mem0 Server 路由的站点 API。Server 使用 Mem0 OSS 2.2.1 和 openGauss Lite 8.0.0-RC1，按嵌入模型与维度区分表，按租户、数据集、用户与实例生成主体。共享的 history 表 按记忆 ID 清理，单主体按 ID 游标分页对账。检索按发布 ID 和原文再次核验 |
| [四层记忆与画像](knowledge-levels.md) | 事实、明确关注、行为归纳和画像共用 Mem0。画像按类型更新，消费时按主体、层级和生效状态读取并对照发布清单核验来源。六组 15 个方向按证据归纳，汇总为 4 份可独立更新的心智模型 |
| 发布和撤回 | 快照包含数据集、主体、可见记录、模型、时间边界和控制项。变更后旧快照整体失效。撤回后按反向引用清理受影响的记忆及历史，按剩余证据重算。旧库备份与原始输入文件不在清理范围。未提供跨模型集合自动迁移 |
| [MCP](../../personainsight-api/src/personainsight/mcp/server.py) 与 [对话运行时](../../example/agent/runtime.py) | LangGraph 串联两个 create_agent。Context Agent 自主选择只读 MCP 工具，Answer Agent 仅能使用获准的 tavily_search。导读由独立节点生成 |
| [项目 Dashboard](../../personainsight-console) | 登录后通过同源代理访问 Server。画像与证据由服务端核验当前快照，语义搜索使用 /search。管理员数据在openGauss 管理表 中 |

## 目标架构与设计约束

单机演示用站点 openGauss 模拟 2012 网站。按账号绑定调用上下文，模拟账号切换不提供真实登录安全保证。

## 1. 部署与读写边界

```mermaid
flowchart LR
  S[网站事件与授权] --> B[(openGauss 业务表)]
  B --> W[后台 Worker]
  W -->|内部写入和清理| M[Mem0 Server]
  D[项目 Dashboard] -->|管理 API| M
  M --> Q[(openGauss)]
  M --> H[(独立 history 库)]
  W -->|事务发布| B
  A[对话 Agent] --> R[只读 MCP]
  R -->|候选| M
  R -->|授权、版本和原话核验| B
  A -->|公开词| T[Tavily]
  R -->|精简画像| P[问题推荐 Agent]
  I[本次文章] --> P
  A --> L[生成模型]
  P --> L
  W --> L
```

记忆服务集中持有 SDK 和 history 连接，查询与写入使用不同权限。Worker 独立运行，停机不影响已发布且仍有效的结果。MCP 与 Agent 不直接访问向量库。管理视图只读，选择本人后可沿“画像字段 → 观察 → 事实 → 原文”展开，查看任务和命中被排除的原因。越权来源不得出现在调试信息中。

## 2. 最小数据契约

所有业务键均含 tenant、dataset、user，文章目录以租户和数据集为范围另查读者权限。主体由可信会话确定，禁止从模型参数接受 user_id、agent_id、run_id、集合名或任意过滤器。跨会话偏好按用户查找，会话 ID 只作溯源。

| 记录 | 关键字段 | 约束 |
|---|---|---|
| source | source_id、version、occurred_at、action、object_id、原文或指针、consent、valid_until | 事件按 ID 防重，历史标题随事件存。聊天以会话和消息联合定位 |
| policy | revision、personalization、blocked_topics、withdrawals、acl_version | 纠正、撤回、权限变化先改读策略，并使旧缓存失效 |
| outbox | job_id、stage、source_version、revision、状态、attempt、next_retry、trace_id | 与源变更同事务。相同业务任务键只有一个执行者 |
| claim 与 evidence | claim_id、kind、direction、basis、text、有效区间、来源 ID 和版本集合 | 事实或观察与来源多对多，支持按来源反查所有派生项 |
| memory_map | claim_id、revision、write_key、memory_id、状态 | 写入前登记意图，成功后登记实际 ID。未发布的向量不可消费 |
| profile 与 publication | field、value、claim_ids、as_of、expires_at、revision、status、question_profile | 同一事务切换可读版本与导读快照。空字段显式标为证据不足 |

Mem0 保存一条可独立解释的陈述，元数据只含 write_key、claim_id、kind、direction、revision 等必要标量。完整证据集合留在业务库。按 memory_id 读取、更新、查历史或删除前先核对归属，禁止把知道 ID 当作授权。若版本不支持所需业务过滤，必须保留主体预过滤，在服务内扩大候选再校验业务字段。主体过滤异常时停用语义查询。

## 3. 写入、发布与重试

同步设计见[记录级变更与记忆发布](incremental-sync.md)。按来源版本接收批次，按主体调度任务，使用反向引用定位撤回范围。发布前复核完整清单和变更水位。失败保留未确认事件并暂停业务查询，直至恢复发布。

**以 C01 为例。** 原文键为 `chat:S01:C01`，内容为“以后推荐技术文章时，优先给我工程案例。”事实保留“技术文章”范围，偏好归纳引用该事实，发布到 preferences。问原话时 search 找到关联 ID，再从源读取逐字内容。若 C01 撤回，先拒绝该来源和所有依赖项，导读快照也立即失效。即便向量仍命中，也不能进入提示词。

## 4. 查询与输出

### 4.1 LangGraph 双 Agent 执行流程

```mermaid
flowchart TD
    Q[用户问题] --> P[prepare · 绑定账号、个性化等级和网络权限]
    P --> I[Context Agent · 模型识别任务、所需资料和联网需求]
    I --> C[Context Agent · create_agent 自主选择查询与补查]
    C <-->|只读 MCP| M[search_memories / query_user_data]
    M <--> S[Mem0 Server / openGauss]
    M -->|权限和发布清单校验| DB[(openGauss)]
    C --> K[模型选定本轮资料编号和公开检索词]
    K --> A[assemble_context · 校验授权与版本、去重、按编号取原文]
    A --> B[Answer Agent · create_agent]
    B <-->|仅允许联网时| T[tavily_search]
    B --> E[流式回答与出处核验]
    A -->|已提供导读文章| G[独立导读生成与逐题来源校验]
```

1. [Context Agent](../../example/agent/context.py) 先通过真实模型产出结构化任务描述。明确查询本人当前画像且只需摘要时，按模型给出的字段清单合并查询，取齐后直接使用对应证据。其他任务或摘要缺失时由模型在 create_agent 中决定查询对象、工具、日期、关键词和补查顺序。菜单编号只用于加载问题及演示输入，不传给路由模型。同轮独立查询可并发执行。模型可以不取站内数据。每次最多八次站内查询，预算耗尽后要求模型基于已有结果完成选择。
2. 站内工具返回本轮有效的 K 编号。模型选择编号并报告资料缺口。程序验证这些编号，按原始结果组装画像、记忆、观察和行为记录，保留记录关联的文章出处及已有证据引用。授权或来源版本变化即停止，选择校验失败交由模型修正，连续失败则报告错误。模型没有写入能力。
3. [Answer Agent](../../example/agent/runtime.py) 只接收用户问题、选中的上下文和资料缺口。进入回答阶段后拒绝站内 MCP 调用。联网意图和查询词由 Context Agent 提出，程序只允许公开词表内的词外发。Answer Agent 唯一可用的工具为 tavily_search。使用 --scope site 可强制禁用联网。站内模式下回答工具列表为空。
4. 附带文章的导读请求也先经过 Context Agent 选择画像。出于资料范围限制，该入口只开放获准的画像读取，随后由[导读节点](../../example/agent/guide.py)匹配文章短语、生成问题并核验来源。
5. --json 返回 intent、selection、context_rounds、context_tools 和 agent_tools。agent_trace 中的 phase 区分 context_agent 和 answer_agent。工具组合与轮次由模型动态决定。模型服务不可用时没有预设任务路径或代答。

### 4.2 读取接口及输出

| 接口 | 输入 | 行为 |
|---|---|---|
| search_memories | query、filters、top_k、start、end、temporal_mode、half_life_days、time_weight、min_score、behavior_weights、sort_by、fields、expand_sources | openGauss 先过滤，Mem0 评分，服务端按请求执行时间调整，最多 20 条 |
| query_user_data | filters、start、end、limit、cursor、group_by、periods、fields、expand_sources | 精确查询。读取画像可用原生 get_all，游标分页、日期范围及去重统计由 Server 扩展完成 |
| tavily_search | 经审核的公开技术词 | 仅 Answer Agent 可用，不传个人标识、内部项目、原话、画像或私有链接 |

模型选择检索范围和工具。按自然周比较时一次传 group_by=week，多个窗口一次传 periods。详见[分组统计、排序和证据展开](../api/retrieval.md)。日期以北京时间为准，含开始日、不含结束日。禁止把语义 Top-K 数量用作总数。精确 Fact 查询返回 count（事件数）、articles（去重文章数）和 cursor。limit 为 0 时不返回正文。分页采用事件时间倒序和记忆 ID 升序，使用 COUNT(DISTINCT ...) 在同一读快照内计算文章去重数。

[服务端扩展](../../personainsight-api/src/personainsight/api/site_index.py) 在管理员认证后使用 Mem0 绑定的 openGauss 索引。批量写入另要求服务端密钥。应用绑定主体，模型只能传白名单元数据。当前 DataVec 表采用[先过滤后打分](../../personainsight-api/src/personainsight/providers/vector_store.py)的精确向量查询，避免其他用户的全局近邻挤掉小集合结果。成本随过滤后的向量数增长，生产规模需另行压测。

对话通过 astream 的 messages 模式接收模型片段，图递归上限为 16 步。终端显示工具进度，跳过原始 ToolMessage。每次调用前后校验版本，流式期间检测 openGauss 变更并复核，已发出的片段无法收回。正文只使用来源编号，外网 URL 由程序按工具结果附上。传入 --json 可读取回答、工具轨迹、来源和证据 ID。生成服务故障时可以独立执行 profile 和 memories 查库。

导读 Agent 输入按标题及摘要去重，合计最多 12,000 字符，链接只允许输入中已有的 HTTP(S) 地址。预览不读画像。CLI 导读节点的生成预算默认 30 秒，可用 --timeout 调整，最多在预算内补查两轮未通过的文章。每组按文章编号、问题、理由、依据和重复性校验后再展示。返回 questions、reasons、sources 一一对应，记录 model_count、stop_reason 与 first_question_ms。零组时首条耗时为空，不能用模板补齐。

### 4.3 时间范围和排序

Context Agent 自主选择时间参数，工具层校验参数并绑定当前用户和站点回放日期。MCP 不允许模型设置 as_of。单日 event_date 和范围 start、end 互斥。北京时间按自然日计算，用户说“12 月 1 日至 21 日”时传 [12 月 1 日, 12 月 22 日)。历史记录的可检索性和当前生效状态相互独立。需要当前有效证据时传 status=active。

1. Fact 的时间锚点取 occurred_at。Memory、Observation、Profile 使用有日期的证据中最新一条的发生时间，另存最早证据时间。无日期的记录不匹配日期范围，不指定日期时保留原分。时间窗口针对最新证据日，不能据此还原当时的历史画像。
2. Mem0 Server 通过 POST /search 的可选 search_time 对象接收日期和模式。请求上下文隔离各自的日期范围。向量查询和 BM25 查询都在召回前应用相同的主体、元数据和日期过滤。query_user_data 的精确计数和游标分页使用相同日期边界，不参与时间评分。
3. 未使用其他排序时，semantic 直接保留 Mem0 分数及顺序。balanced 的默认权重为 0.3，半衰期 14 天。recent 的默认权重为 0.7，半衰期 7 天。后两者允许覆盖 time_weight（0 到 1）和 half_life_days（1 到 3650）。权重为 0 时沿用原排序。
4. 启用时间、行为或热度重排时，服务在 Mem0 的前 2,000 个候选内计算 `score = base_score × (1 − w + w × 2^(−age_days / H)) × behavior_weight`，默认按调整分降序返回 Top-K，热度模式优先按本人匹配的文章互动次数排序。base_score 是 Mem0 的原始综合分。age_days 由站点当前日期减时间锚点日期得到，最小为 0。超过候选窗口时，temporal.candidate_limit 会标记上限，终端提示缩小查询范围。只把最终命中发给模型。对更多数据需评估候选覆盖率和响应时间。
5. 工具结果在 temporal 中返回模式、原分、参考日期、年龄、权重、半衰期和实际乘数。终端打印分数变化。回答上下文保留业务日期与证据时间，省略内部评分。详见[评分实现](../../personainsight-api/src/personainsight/engine/retrieval/temporal.py)和[真实联调测试](../../tests/evaluation/test_temporal.py)。

## 5. 生命周期与用户控制

业务时间使用 Asia/Shanghai。按发生日零点加天数计算到期，显式 valid_until 更早时从早。未来事件未到时不可用。对象最新状态优先，取消后旧状态不自动恢复。

| 来源 | 参与当前归纳的期限 |
|---|---|
| 浏览内容、AI助手提问 | 30 天，明确长期偏好独立保留 |
| 评论内容、发布评论、分享内容 | 90 天 |
| 收藏内容、点赞内容、搜索 | 分别 180、60、14 天，取消收藏立即失效 |
| 发布内容、擅长领域 | 365 天后转历史或待复核 |
| 关注的学术领域、关注的技术要素、订阅品牌 | 到取消为止 |
| 火花奖、创新先锋 | 长期留存，按阶段归因 |
| 接口专家领域、技术要素Owner、根技术领军/成员、技术货架负责人、所在部门 | 任期结束或职责变更时更新 |
| 加入的会战/突击队、难题揭榜 | 结束后转历史 |

衰减权重为 2 的负“已过自然日数除以半衰期”次方。搜索半衰期 7 天，浏览和点赞 14 天，分享和发布评论 30 天，收藏 60 天，其余有效记录默认权重 1。阅读兴趣按近 30 个自然日归纳，演变比较相邻的两个 15 天窗口。历史对比可查获准历史，不恢复当前已过期推断。

- **纠正**立即屏蔽对应主题的推断及同义表达，保留真实收藏和显式搜索。推荐词、排序理由、导读版也要重算。
- **撤回**先登记禁止读取和撤回版本，再清除授权范围内的原文副本、映射关联的向量、缓存、派生结论和摘要。多来源结论用剩余证据重算。核验 history、日志、备份及其他持久副本，SDK 删除成功不能证明全部清除。若 history 无法逐条清理，隔离旧库，以仍获授权的数据重建并按保留政策销毁旧副本。未完成标为清理中。
- **调度**演示 Worker 每 30 秒检查增量，兴趣、工作按日复核，身份、偏好按周复核。普通行为合并，单日同主题第六篇不同文章首次触发，30 分钟内合并。明确偏好、职责和任务变更优先。测试可冻结时钟、暂停任务或手动执行 nightly，过期判断在读时独立生效。
