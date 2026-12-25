# 2012 网站的记录级变更与记忆发布

设计目标是让单条记录的新增、修改和撤回可以重放、核对和恢复，保留无关记忆的 ID。实现范围是项目的写入入口、Worker、Mem0 适配层和 openGauss。上游 Server 与 SDK 源文件保持原样。

## Mem0 原生能力与站点职责

固定版本为 mem0ai 2.2.1，参见[官方 OSS Python 指南](https://docs.mem0.ai/open-source/python-quickstart)。采用 SDK 负责单条记忆的生命周期，站点负责把业务来源映射到记忆、约束权限以及确认同步完成。

| 场景 | 复用的 Mem0 能力 | 站点保留的逻辑 |
|---|---|---|
| 单条事实、已归纳的记忆 | `Memory.add(infer=False)` | 每条记录携带业务来源、版本和去重键 |
| 多条事实 | SDK 的 `embed_batch` 和 `_create_memory` | 公开 add 的 metadata 在消息间共享。每条事实需要独立元数据，批量路径保留小型适配器，每批至多 10 条 |
| 同来源事实或同类型画像变更 | `Memory.update` 保留 ID，SDK 管理向量、实体关联和更新历史 | 以主体内 document_id 或 profile_type 匹配，清空失效的可选字段。原记录已经删除时需重新新增 |
| 查询与历史 | `Memory.get`、`get_all`、`search`、`history` | 发布校验、分页对账、业务统计与权限检查 |
| 用户撤回 | 先调用 `Memory.get` 检查归属，再调用 `Memory.delete` | SDK 删除历史仍含旧正文，撤回需清除对应 history。向量已丢失时也需补清孤立历史 |
| 自动提取 | `Memory.add(infer=True)` 在隔离实验中使用 | 当前 SDK 为增量提取和内容去重，不能用它确认来源事件的连续版本或完成撤回级联 |

来源版本与 SDK 的记忆历史含义不同。版本 2 的同一条事实更新后保留同一个 memory_id，历史中可以看到 ADD、UPDATE。撤回后不再保留该 ID 的正文历史，只记录不含正文的业务审计。站点将一次同步 SDK 写操作和它调用的 openGauss 向量及历史适配器放入同一事务。一个用户的整个同步批次仍包含多次独立调用，最后另行提交发布清单。

## 统一 Worker 实际执行流程

![业务提交、轮询、互斥、恢复、对账与发布](../assets/async-worker-flow.svg)

业务事务提交后即可返回。一个常驻 Worker 处理当前租户的所有已初始化主体。主体是用户、数据集和实例的组合。当前演示配置支持 zhang、yi 各自的 baseline 和 extended。调度器在运行时发现这些账号新初始化的数据集。新增账号仍需在站点配置和数据入口中注册。

- [通用调度器](../../personainsight-api/src/personainsight/workers/runner.py) 负责分配空闲线程、按到期时间唤醒、隔离异常和停机排空。[共享资源池](../../personainsight-api/src/personainsight/workers/pools.py) 控制摘要和索引写入的并发。两者仅依赖 Python 标准库。
- [同步适配器](../../personainsight-api/src/personainsight/workers/scheduler.py) 从 openGauss 读取轻量待办，每个在途主体独立使用数据库连接和 HTTP 客户端。[同步实现](../../personainsight-api/src/personainsight/services/site.py) 继续负责恢复、版本校验和发布。手动 sync 等待主体锁，自动任务拿不到锁时返回 busy。
- 同一主体多次写入合并为一行。撤回、权限变更、纠正为 0，普通变更为 1，维护对账为 2，合并保留较高优先级。同级按最近变更时间排序。每个空位重新选取任务，不提前向线程池塞入整轮任务。成功后仅在有新待办或对账到期时加载原文。演示使用固定业务时钟，写入 clock 也会触发同步。
- 版本失败的下次重试时间保存在 spark_persona_core_sync_task。新变更会绕过旧的调度等待，再由版本检查判断是否可执行。旧快照不能确认新增事件。退出后会话锁自动释放，重启时重新审计，未完成任务从待办、变更日志及同步计划恢复。

### 私有模型与大批量写入

在项目 .env 中设置以下参数，重启 Worker 生效。调整前先看 .runtime/worker.log 的 started 记录。用 Dashboard 的来源页或 `./scripts/run_example.sh status --dataset extended` 查看当前版本的状态、未确认数和重试信息。页面在加载或刷新时读取状态。

| 环境变量 | 默认 | 含义 |
|---|---:|---|
| MEM0_SYNC_SUBJECTS | 4 | 同时加工的主体数，范围 1–64 |
| MEM0_SYNC_LLM | 1 | 整个进程同时进行的同步摘要请求数，范围 1–16 |
| MEM0_SYNC_BATCHES | 3 | 共用的索引写入并发，范围 1–32。新增事实每批最多 10 条，更新与派生记忆按条提交 |
| MEM0_SYNC_FOCUS | 10 | 当前任务摘要优先级，0–99 |
| MEM0_SYNC_PREFERENCES | 30 | 长期偏好摘要优先级，0–99 |

摘要仅在有证据且输入缓存失效时提交。排队得分为到达时刻的单调秒数加上任务级别 × 100 加上字段优先级，低分先执行。同级同字段先到先执行，等待 20 秒的偏好摘要可赶上新来的普通同级任务摘要。执行中的推理不会被中断。把 FOCUS 和 PREFERENCES 的值互换即可让偏好优先。撤回清理在生成摘要前执行。

每个主体最多提前提交一个并发窗口的索引请求，失败时取消排队项并等待在途请求结束，再释放主体锁。私有模型紧张时先保持 LLM 为 1，按嵌入服务和数据库容量调整 BATCHES。该上限仅覆盖当前进程，前台问答、其他租户和另起进程的手工 sync 独立使用模型。需要严格控制总量时让业务只提交变更，由单个 Worker 消费，同时在模型服务端限制全局并发。普通增量读取用户发布清单，按依赖加载来源和相关索引。完整对账时峰值内存仍随主体大小和并发数增加。

同一运行目录通过租户文件锁防止重复启动。SIGTERM 停止领取并等待在途任务完成。run_stack.sh 负责启动，进程退出后可重跑启动脚本。生产环境由 [Compose](../../docker/compose.yaml) 管理后台进程，不要同时运行本地 Worker。

## 从业务提交到发布

```mermaid
flowchart TD
  A[业务事件或带版本的变更批次] --> B[校验权限、来源 ID、版本和内容]
  B --> C[同一事务写原文、版本、变更日志和待处理标记]
  C --> D[统一 Worker 扫描已初始化的用户和数据集]
  D --> E[取得主体级数据库锁和变更水位]
  E --> F[读取上次清单和来源反向引用]
  F --> G[补偿未完成删除，清理撤回相关的向量和历史]
  G --> H[复核生命周期，重算变化的摘要和依赖结论]
  H --> I[复用未变 ID，差异写入并清理过时记录]
  I --> J{远端对账和来源版本均通过}
  J -->|是| K[同一事务提交清单、引用、同步版本、日志确认及审计]
  J -->|否| L[拒绝发布，保留未确认事件并重试]
  L --> D
```

业务变更与待处理事件同事务提交。消费者允许重复执行，只有发布事务成功才确认该主体水位以内的事件。每个主体按租户、用户、数据集和实例隔离。每次同步独占该主体的 openGauss 会话级互斥锁，处理期间仍允许业务写入。发布阶段锁定用户版本行并复核快照及变更水位，拒绝并发写入期间生成的过时结果。站点查询在来源改变或正在加工时拒绝使用旧清单。

| 表 | 责任 |
|---|---|
| spark_persona_core_source_change_log | 按主体、来源、版本记录操作和摘要，不保存原文。未确认记录可重放 |
| spark_persona_core_sync_source_state | 每个来源的最新业务版本、已同步版本及删除标记 |
| spark_persona_core_memory_source_ref | 来源到受管记忆的反向引用。保留同一 ID 历史版本的引用，便于撤回时清理历史 |
| spark_persona_core_memory_delete_task | 先记录删除意图，再按主体验证并清理向量及历史。中断后按 ID 补偿 |
| spark_persona_core_sync_audit_log | 每次同步的状态、变更水位、增改删和复用数量、错误类型 |
| spark_persona_core_sync_task、spark_persona_core_sync_pending_user | 用户级调度、失败退避和待处理提示 |

## 写入约定

现有 events、message 和 withdraw 入口继续有效。外部业务系统可以把明确的变更批次交给 `./scripts/run_example.sh changes 文件名 --user zhang --dataset extended`。示例中的三个动作属于同一批次，最终状态为已删除。

```json
{"items":[
  {"op":"INSERT","id":"event:demo-change","version":1,"body":{"event_id":"demo-change","article_id":"A06","action":"view","title_at_event":"推理优化","occurred_at":"2026-12-20T10:00:00+08:00"}},
  {"op":"UPDATE","id":"event:demo-change","version":2,"body":{"event_id":"demo-change","article_id":"A06","action":"favorite","title_at_event":"推理优化","occurred_at":"2026-12-20T10:00:00+08:00"}},
  {"op":"DELETE","id":"event:demo-change","version":3}
]}
```

同一来源从版本 1 开始，更新和删除必须提供下一连续版本。UPDATE 提交完整新记录，保留业务 ID。已处理版本与操作、摘要都相同时跳过，冲突、跳号或越权则整批回滚。删除保留墓碑，旧事件重放不能复活原文。历史数据以现存记录为版本 1 建立基线。源文件是演示初始化输入。真实网站需调用变更入口或将 CDC 转换为上述协议，直接编辑 JSON、绕过入口写表均不属于该协议。

## 局部更新与故障恢复

1. 通过反向引用和上次清单找到直接依赖及历史依赖。撤回先清理相关旧 ID 和历史，再用剩余证据重算。无关记录沿用原 ID。普通修改保留可匹配事实和画像的 ID，保留其更新历史。
2. 生命周期、排序取样和规则可能引入新证据，例如删除最新收藏后旧状态重新有效。按状态键和来源依赖复核，保留定期完整对账，按输入摘要复用未变化的模型输出，按写入键复用未变化的向量。局部增量主要减少模型和向量写入成本。
3. 向量与历史的受管删除由站点服务按主体校验并在同一数据库事务完成。普通写入和业务发布仍分事务，失败或崩溃时保留上次清单作为恢复依据，禁止查询中间版本。由于管理员能直接访问原始索引，管理端仍可能看到中间数据。
4. 统一 Worker 在当前租户扫描已初始化的演示账号和数据集，合并同一主体的待处理事件，周期性复核生命周期和已发布索引。失败后等待 5、30、120 秒，连续第四次失败暂停该版本的自动重试，可手动 sync --force 恢复。实际延时受轮询周期影响。不同主体独立处理。
5. 删除不覆盖原始演示文件、外部日志、历史备份或嵌入模型切换前的离线旧库。升级前已经丢失的历史证据映射无法从当前清单完整还原。

## 运行和验证

- `./scripts/dev/run_stack.sh` 默认启动当前租户的统一进程，PID 和日志位于 `.runtime/worker.pid`、`.runtime/worker.log`。用 `MEM0_AUTO_WORKER=0` 跳过自动启动。手动启动使用 `./scripts/run_example.sh worker-all --interval 3 --audit-interval 3600`。按优先级并发处理待办，空位及时补充。启动时和每小时检查索引 ID、正文与目标元数据，发现不一致时重新对账。该检测不校验每个向量分量。
- `./scripts/run_example.sh status --user zhang --dataset extended` 的 unconfirmed 表示未确认变更数，deletions_pending 表示待补偿删除数。正常处理完成时应均为 0。审计中的 inserted、updated、deleted、kept 是本轮已确认操作数。HTTP 响应丢失时，后续尝试可能把已完成的写入计为复用。
- 每批 1 至 100 项。普通 event、chat 使用现有导入字段。扩展数据集的完整记录带 activity_type，字段和类型由该用户对应类别的样本约束。修改身份时必须保持字段集合和工号。授权撤销应提交 DELETE，不再提交无授权的聊天正文。
- 第一次同步为旧清单补充来源摘要。此后未变事实经来源摘要、同步版本、生命周期状态和已发布内容校验后复用。计算状态及按需索引校验见[用户记忆扩展设计](../design/memory-extension-design.md)。完整对账成本随用户数据量增加。
- [隔离租户集成测试](../../tests/integration/test_incremental.py) 会调用真实模型与嵌入服务，覆盖整批回滚、幂等重放、锁竞争、同 ID 更新、撤回、删除前超时、远端写成功后丢失响应、发布前并发修改、定期对账修复和历史清理。测试结束清理随机租户数据。
