# Mem0 四层记忆与画像治理

[22 类来源、2 类记忆、4 组 8 个方向与画像映射](../design/memory-profile-design.md)

## 设计取舍

个人画像需要按类型完整读取，也需要按问题语义召回。使用同一套 PersonaInsight 记忆服务 和 openGauss 索引可以复用两条读取路径。事实、提取记忆、认知和画像的证据强度不同，回答时应保留层级。不能因一次浏览就断言用户擅长某项技术，也不能把归纳出的兴趣再当作独立证据重复计数。

openGauss 保管原始事件、授权消息、身份、访问控制、发布清单、画像版本计数和证据关联。每个声明在 Mem0 中有正文、向量和可过滤的属性。openGauss 业务表 的发布清单保存 ID、内容摘要、元数据和证据引用，读取时用 Mem0 正文复核摘要。另保留增量归纳的中间结果缓存。openGauss 的 history 表单独维护变更记录。当前单机版不接入 GaussDB。

```mermaid
flowchart LR
  DB[(openGauss 原始记录)] --> V[权限、有效期和纠正校验]
  V --> F[事实 fact]
  V --> M[明确关注和长期偏好 memory]
  V --> O[四组观察 observation]
  M --> P[画像 profile]
  O --> P
  V --> P
  F & M & O & P --> S[PersonaInsight 记忆服务]
  S --> I[(openGauss)]
  S --> C[按 ID、正文和属性核对]
  C --> B[(openGauss 发布清单)]
  S --> R[画像与证据、认知与观察、MCP]
  B --> R
```

## 生成与分层

| knowledge_level | 当前生成规则 | 示例或边界 |
|---|---|---|
| fact | 全量已发生、可见且未被纠正策略屏蔽的记录，每个来源 ID 一条 | 浏览、收藏、经授权的用户原话。精确计数由 PersonaInsight 记忆服务 在 openGauss 中完成 |
| memory | 有效主题关注、品牌订阅及授权用户消息中的明确关注和长期偏好 | 全量保留有效关注，不把收藏当作关注声明 |
| observation | [四组、8 个方向](../design/demo-design.md)按可用证据生成。允许同一方向多条观察 | 结构化记录用规则统计，各方向按配置结合模型提取。证据不足留空 |
| profile | 从正式资料、记忆和观察汇总四份独立心智模型 | 每个主体每种模型至多一条生效记录 |

记忆的 `memory_sources` 和 `extraction` 标明来源名称及规则、模型或混合提取方式。

`observation_group` 和 `observation_direction` 标注组和方向。按引用中不同文章 ID 计算 `article_count`，至少两篇才标记 `cross_article`。来源详情由管理员接口 `GET /site/sources` 分页读取，支持 dataset、user、source、offset、limit。未指定 source 时只返回目录和计数。两组样本都按近 30 天判断阅读兴趣，近 14 天的搜索单独归纳关注点。一个用户可以同时有多个兴趣观察。

| profile_type | model_key | 模型 |
|---|---|---|
| identity | identity_expertise | 身份与能力 |
| interest | interests | 兴趣与关注 |
| current_work | current_focus | 当前工作与目标 |
| preference | preferences | 个人偏好 |

专业经验与协作关系保留在观察层，符合证据要求的内容可以进入身份与能力。旧的独立 expertise 和 relationship 画像随重新发布退出生效集合。

## 元数据与生命周期

所有受管记录用 `infer=false` 写入。正文参与嵌入。`knowledge_level` 和 `status=active` 用于过滤，画像另有 `profile_type`。单主题提取记忆与观察携带 `topic`，多主题画像不强填单一主题。`source` 区分 website、chat、multi_source。无校准数据时省略 confidence。默认沿用 Mem0 排序。可选[时间排序](architecture.md#43-时间范围和排序)使用业务时间。

`evidence_count` 统计去重来源，`evidence_ref` 是主体和有序来源 ID 集合的摘要。服务按当前发布清单中的记忆 ID 定位 refs，核验元数据、正文和可见性，只有关联的来源会进入页面。摘要不能作为访问凭证。`updated_time` 为实际写入版本的 UTC 时间，事件窗口使用站点回放时钟。

同一主体的同步由 openGauss 会话锁串行化。画像正文或证据变更时通过 PUT 更新原 ID，按类型递增 version。未变的条目复用原版本和时间。同一来源的事实以 document_id 匹配，调用 Mem0 更新已有 ID。其他条目按内容和引用去重。过期、已结束及被新状态替代的事实保留历史状态，未授权、已撤回或被屏蔽的记录退出索引。显式撤回时通过 spark_persona_core_memory_source_ref 和上次清单清理依赖该来源的记忆及其历史，按剩余证据重算，保留无关 ID。普通纠正保留 Mem0 更新历史。

业务发布和 Mem0 写入使用同一个 openGauss 数据库，但各自提交事务。同步期间旧业务快照不可用，写后对账并复核来源版本才能发布。失败时再次同步。管理员原始列表可能显示同步中的数据，不能将单独的 active 标记作为业务授权或发布成功的凭证。单主体对账按 ID 排序，每页 250 条，按上页末条 ID 继续读取，再比对总数和 ID 唯一性。

派生记录的 evidence_start_at 和 evidence_end_at 表示最早、最晚的有日期证据，evidence_end_day 用于日级过滤。来源均无日期时不推测时间。写入时间和同步时间不参与时间衰减。对同一条记录仅补齐证据时间时保留原 ID 和画像业务版本。

## 文档索引

一条行为对应一条 Fact。同篇文章的浏览和收藏保留不同的 `document_id`，通过 `article_id` 关联。标准化正文只包含源记录中的信息。按来源采样最近有效记录（浏览 10 条，其他默认各 4 条）只影响部分摘要生成。全量 Fact 索引和历史统计不受采样限制。

| 字段 | 作用 |
|---|---|
| record_type、document_id | 标识 document 与原始记录 |
| source_code、source_name、source_type | 22 类来源编号、名称和动作。基本资料单列 |
| event_date、occurred_at | 北京时间日期和时间。内部使用 event_day 过滤和 event_ms 排序 |
| article_id、title_at_event、topic | 来源中确实存在时保留，用于去重、出处和主题过滤 |
| status | active、expired、ended、superseded 或 review。未来记录到达发生时间后才索引 |

Worker 单条使用 Memory.add(infer=False)。多条事实每批最多 10 条，用 Mem0 的 embed_batch 与 infer=False 路径的 _create_memory 写入，包含真实向量和 Mem0 history。该扩展依赖固定版本的 Mem0 内部方法，升级 SDK 时须执行真实写入和撤回测试。

## 查询

`GET /memories` 支持 user_id、knowledge_level、profile_type、status 和 topic 等值过滤。列全画像使用精确列表。语义搜索使用 `POST /search`，将主体和元数据一起放在 filters 中。主体由业务入口绑定，包含用户、数据集和实例信息。语义搜索只返回相关候选，不保证覆盖全部画像。

```bash
./scripts/run_example.sh profile
./scripts/run_example.sh memories --knowledge-level observation
./scripts/run_example.sh memories --knowledge-level profile --dataset extended
./scripts/run_example.sh memories '推荐哪些推理文章' --profile-type interest
.venv/bin/python -m tests.e2e.test_stack
```

Dashboard 的 Memories 可按层级过滤并查看元数据。认知与观察、画像与证据各自限定层级，支持按用户和数据集切换、证据展开及语义搜索。Entities 按 Mem0 主体统计，同一用户的不同数据集分开显示。
