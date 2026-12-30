# 用户记忆扩展设计：配置化定义与增量更新

[22 类来源、2 类记忆、4 组 8 个方向与画像映射](../design/memory-profile-design.md)

**已在站点扩展层实施。** 适用于 2012 网站的用户记忆与画像服务。目标是在不修改 Mem0 原生 Server 和 SDK 源码的前提下，让业务团队可以扩充来源、观察和画像，同时减少重复读取、计算和写入。

## 1. 一分钟看懂方案

网站记录用户做过什么，观察归纳这些记录能说明什么，心智模型把有证据的结论整理成下次服务时可用的用户画像。**这里的“心智模型”是一份有明确用途的摘要**，例如“兴趣与关注”。新增一份摘要不需要训练一个新模型。

假设用户今天浏览了一篇介绍昇腾推理优化的文章。系统先保存这次浏览，再检查近期阅读是否已形成稳定兴趣。如果只有这一次浏览，就保留事实，不把它写成长期兴趣。若已有多天阅读和收藏证据，系统再更新相关观察，判断“兴趣与关注”是否需要改写。用户的岗位和专业能力无需因此重新计算。

本次引入 **3 份配置文件、1 张计算状态表**，由项目现有 Worker 加载并执行。扩展逻辑放在项目自己的 Python 模块中，不要求单独部署服务。

| 组成 | 回答的问题 | 示例 |
|---|---|---|
| `config/memory/sources.yaml` | 可以使用哪些记录，保留多久 | 浏览、收藏、部门变更 |
| `config/memory/observations.yaml` | 依据什么证据得出什么结论 | 近 30 天内是否持续关注某个主题 |
| `config/memory/profiles.yaml` | 哪些结论组合成哪份画像 | 将技术兴趣和明确关注整理成兴趣摘要 |
| `spark_persona_core_profile_compute_state` | 哪位用户的哪项结果需要更新 | 技术兴趣待计算，身份与能力已是最新 |

现有调度队列、来源版本、证据引用、同步审计和删除补偿继续使用。

## 2. 哪些可以改配置

22、8、4 是当前定义数量。一个方向可以得出多条观察，也可以因为证据不足而没有结果。每位用户只生成有依据的画像。

| 配置文件 | 已支持的调整 | 需要额外开发的情况 |
|---|---|---|
| [22 类来源](../../config/memory/sources.yaml) | 启停、分组、有效天数、时间衰减、状态判定字段和现有行为类型映射 | 新上游表、新字段格式或新的授权方式需要站点适配器 |
| [4 组、8 个观察方向](../../config/memory/observations.yaml) | 指定来源、计算器、阈值和版本。任务及交互偏好支持调整提示词和字数 | 全新的推断方法需在[观察模块](../../personainsight-api/src/personainsight/engine/observations.py)实现并登记输入和参数 |
| [4 份心智模型](../../config/memory/profiles.yaml) | 增减画像，选择观察、顺序、长度和存储类型。支持身份、兴趣和组合摘要三种生成方式 | 新的生成方式需在[站点 Worker](../../personainsight-api/src/personainsight/services/site.py)实现 |

基本资料和关系分别用 `identity`、`relation` 引用，单独管理。明确关注和浏览收藏的主题信号可直接进入兴趣摘要，技术兴趣观察也复用这组信号。停用技术兴趣观察时仍须保留其参数定义。需要停止使用某类来源时，应停用对应来源并完成发布。停用不删除原始数据。

请求日志用于接口排查，正文不会自动写入用户记忆。历史“AI 助手提问”只接收有独立授权的用户提问。扩展层不采集 Agent 内部输入输出。Mem0 原生 Server 和 SDK 保持不变。

### 示例：增加第 9 个观察方向和第 5 份画像

在 `observations.yaml` 的 `observations` 列表末尾追加以下条目，复用按活跃天数统计的计算器。近 7 天至少有 3 天浏览才生成观察。

```yaml
- code: reading_days
  name: 近期阅读频率
  group: reading
  sources: [browse]
  calculator: active_days
  parameters: {window_days: 7, min_active_days: 3}
  version: 1
```

在 `profiles.yaml` 的 `profiles` 列表中追加一项。省略 `prompt` 时在本地拼接结论。配置 `prompt` 后，有观察证据的字段参与同一批模型合成，`rule` 仍用于界面说明。若只想把结果加到现有个人偏好中，将 `reading_days` 加入该画像的 `observations` 即可。

```yaml
- code: reading_summary
  name: 阅读习惯
  profile_type: reading_habits
  rule: 汇总近期阅读频率和内容偏好
  observations: [reading_days, content_preference]
  generator: compose
  max_chars: 165
  version: 1
```

两个示例仅用于说明，默认配置仍为 22 / 8 / 4。使用已有来源结构和计算器时，无需加表、加列或修改 Mem0。

**发布配置**　保留现有来源编号、业务名称、对象编码和画像存储类型。规则变动时递增相应版本。先在项目目录执行 `.venv/bin/python -c "import personainsight.models.registry"`，检查重复编码、输入依赖、分组和参数。将同版配置部署到 API、Worker 和检索进程并重启，容器需重新构建或挂载同版配置。当前不支持热加载。部署前保留上一版配置，回退时恢复该版本并重新发布。配置摘要变化后，调度器会在启动时检查相关主体，逐人按规则差异计算。

## 3. 如何把一次更新控制在最小范围

| 变化 | 需要检查的范围 | 无需执行的工作 |
|---|---|---|
| 修改一条独立的发布内容摘要 | 该条事实。默认没有观察使用此类记录 | 其他文章、所有观察及画像的重新生成 |
| 多了一次搜索 | 该用户的搜索证据和“技术关注点”。结论或引用变化后检查“兴趣与关注” | 身份与能力、当前工作与目标、个人偏好 |
| 调整某份组合画像的字数 | 取回该画像引用的已发布观察，重新组合这一份 | 再次获取源表或重新推断所有观察 |
| 撤回收藏或变更状态 | 原记录、相同状态对象的历史和受影响的观察及画像 | 将增量批次中没有返回的记录判为删除 |
| 到达时间窗口边界 | 到期方向和依赖画像，必要时更新事实有效状态 | 为没有变动的摘要重复调用模型 |

1. **采集**　[来源适配器](../../personainsight-api/src/personainsight/workers/spark.py)通过 `is_flash` 找到待处理行。行为按主键增量读取，画像 JSON 仅在该行变动时取完整内容，在其管理范围内比较。首次接入、缺少映射或用户恢复时读取该用户完整快照。删除须提供 `del_flag=1`，直接物理删除无法靠该标志发现。
2. **确定范围**　[计算模块](../../personainsight-api/src/personainsight/engine/compute.py)读取未确认事件、旧来源类别、状态键和有效期，按配置找出受影响的方向与画像。对同一状态的历史记录重新判断先后关系。按需补齐各方向所需证据，包括可能重新生效的旧证据。
3. **复用结果**　比较输入、规则和参数摘要，命中时校验旧结果与证据。观察输出没有变化时，可复用依赖画像。仅对确有变化的模型输入发起推断。项目的 `/site/index/lookup` 按主体和 ID 分批核对索引，每批最多 250 条，需要管理员 API 密钥。
4. **确认发布**　写入前后检查来源版本和事件水位。核验通过后，在同一数据库事务中更新计算状态、发布清单、事件确认和源行标志。源行版本变化时保留待同步标记。索引调用在该事务之外，失败时用原有计划、重试和删除补偿恢复。
5. **处理时间变化**　对滚动窗口和已知生效、失效时间记录下次检查时间。调度扫描将到期的实时网站用户写入原有队列，固定演示时钟除外。执行时间受轮询间隔和排队影响。

**边界**　最小更新指按依赖选取计算和写入对象。仍需读取用户发布清单及紧凑来源索引，部分方向需要同类历史或关联文章。首次发布、来源定义改变、权限范围变化、失败恢复、强制重建及定期审计可扩大到完整用户范围。定期索引核验不能代替上游删除通知。

## 4. 数据库如何升级

只新增 [`mem0app.spark_persona_core_profile_compute_state`](../../db/gaussdb-dictionary.md#tbl-spark_persona_core_profile_compute_state)，由[增量脚本](../../db/core/05_profile.sql)创建。联合主键为 `owner_id + object_type + object_code`。一名用户按默认规则有 8 行观察进度和 4 行画像进度，空结论也保存进度。删除主体时通过外键级联清理。到期索引只收录有下次计算时间的对象。

| 需要解决的问题 | 对应字段或已有存储 |
|---|---|
| 规则、证据或输出是否变化 | `rule_version`、`input_hash`、`output_hash` |
| 上次成功处理到哪里，下次何时检查 | `last_event_no`、`last_compute_at`、`next_compute_at` |
| 已有对象是否正在发布或需要重试 | `dirty`、`status`。首次成功前和分派前由 `spark_persona_core_sync_task`、`spark_persona_core_sync_pending_user` 跟踪 |
| 行为对应哪条事实 | `spark_persona_core_sync_user_state.spark_feed_keys` 保存行为 ID 到记录 ID、文章 ID 的映射 |
| 如何复用此前计算 | `spark_persona_core_sync_user_state` 的 `published` 保存配置摘要、规则摘要、证据顺序、来源索引和发布清单，`sync_clock` 记录未来时间边界 |

已有库在初始化或调度器安装阶段执行幂等增量脚本，也可由有权限的账号在 `mem0app` 模式下单独执行。首次同步补齐状态，保留已有记忆 ID。无需修改原业务表、重新导入历史来源或清空向量。回退应用时可保留新增表。仅空库使用[完整建表 SQL](../../db/snapshots/gaussdb-schema.sql)。

## 5. 如何验收

- [来源回归](../../tests/integration/test_spark.py)验证同类多条记录的修改、并发补摘要、失败重试及软删除。[发布回归](../../tests/integration/test_incremental.py)验证版本冲突、撤回补偿和索引修复。
- 查看 `spark_persona_core_sync_audit_log.counters`。其中 `read_sources` 是计算工作集中的来源条数，`read_index` 是核对前取回的索引条数，`computed` 包含刷新到期进度的对象数。这些数字不等于数据库物理扫描量。实际索引写入看 `inserted`、`updated`、`deleted`。
- 以相同来源和业务时间比较增量与完整构建，检查事实、观察、画像、证据及版本。无关记忆的 ID 和版本应保持不变。
