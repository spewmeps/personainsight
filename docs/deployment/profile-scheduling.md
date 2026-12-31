# 用户画像调度器

入口为 `python -m personainsight.workers.dispatch`，也可通过 `MEM0_PROFILE_SCHEDULER=1` 切换原有 `worker-all`。APScheduler 3 负责触发时钟，openGauss 负责持久化任务、执行明细和实例互斥。进程重新启动时重建定时器，从数据库继续工作。每个租户由一名调度主节点协调，可在后端容器内设置多个执行进程。

多副本部署前请先阅读[架构演进](../architecture/production-architecture.md#4-架构演进)。调度主节点通过租户锁避免重复派发。执行进程按用户领取任务，超时未续期的任务可被回收。

## 独立启动和手动同步

在 Linux 或 WSL 项目根目录运行脚本。脚本默认优先使用项目 `.venv`（Python 3.12.10）。如需使用其他环境，可显式设置 `PYTHON` 指向已安装项目依赖的解释器。检查根目录 `.env` 中的数据库、模型及租户配置。同步 Spark 时 `MEM0_TENANT` 与 `MEM0_SOURCE_TENANT` 必须一致。启动时会补建缺失的应用表并检查已启用的 Spark 来源表。

```bash
bash start_worker.sh                     # 后台运行，首次扫描完成后返回
bash start_worker.sh --debug             # 后台启动并显示启动过程
bash start_worker.sh --status            # 查看本地进程、租户调度锁及最近一次调度检查
bash start_worker.sh --logs              # 持续查看后台日志，Ctrl+C 退出查看
bash start_worker.sh --restart           # 等待在途任务结束后重启
bash start_worker.sh --stop              # 停止本地 Worker
bash start_worker.sh --foreground --debug  # 前台调试定时调度
bash start_worker.sh --once              # 前台执行一轮 Spark 同步
```

各命令按需单独运行。后台日志位于 `.runtime/worker.log`，与整套启动脚本共用 `.runtime/worker.pid`。独立启动使用画像调度器，扫描频率由生效的调度策略决定。运行中请勿重复启动同租户的调度器。手动同步不占用后台 PID 文件或租户调度锁，允许与定时任务同时运行。升级时先更新并重启所有旧版 Worker 和 API，更新控制台后再使用并行同步功能。

**本地没有 Worker，但租户调度锁已占用时**，先用 `bash start_worker.sh --status` 查看数据库、租户和最近一次每分钟调度检查（forecast）。调度锁按数据库和租户隔离，同库不同 schema 也会互斥。数据库会话 PID 不能用来停止本地进程。锁被占用只证明有会话持锁，调度检查成功也不能证明每个用户都同步成功。业务结果请查看控制台执行记录。

- Docker 后端开启 `MEM0_AUTO_WORKER=1` 时可自动启动调度器。用 `bash compose.sh logs --tail 100 backend` 查看容器日志。保留容器调度时，无需再次启动独立 Worker。需要手动同步可用 `bash start_worker.sh --once`。
- 若要切换到宿主机调度，先在项目 `.env` 设置 `MEM0_AUTO_WORKER=0`，在维护窗口执行 `bash compose.sh up -d --no-deps --force-recreate backend`，这会短暂重启后端。确认原实例已退出、调度锁释放后，再执行 `bash start_worker.sh --debug`。
- `--status` 返回码 0 表示有会话持锁，3 表示未检测到锁，1 表示查询失败。`--stop` 只针对本项目 PID 文件记录的本地进程。其他实例已持锁时，后台启动会跳过并返回 1，避免重复调度。

同一租户、数据集和 UID 共用一个执行名额。手动同步在读取来源前领取任务，遇到已被占用的用户显示 `busy` 并继续处理下一人。定时调度也会避开手动同步中的用户。跳过用户单独计数，不计入成功或失败。任务运行时定期续期，发布前校验执行编号和有效期。异常退出后，租约到期即可重新领取，默认有效期为 120 秒。手动同步不会清除已有的定时队列，队列任务后续按最新来源状态执行。

管理页面的「定时任务 → 运行概览 → 正在同步的用户」每 5 秒查询一次 `GET /site/console/profile-active`，展示当前租户有效任务的 UID、来源、数据集和开始时间。短任务可能在刷新间隔内结束，可在执行历史中查看。

`--once` 先按 UID 列出扫描时两张来源表中 `is_flash=0` 或为空的行数（含删除标记），随后自动执行，会调用已配置的模型并写库。首次同步可能读取历史行，来源对象数与待同步行数可能不同。终端显示读取、暂存、计算、发布、跳过原因和用户完成比例。异常记录保留待修复，继续处理后续用户。失败或部分完成返回非零退出码。加 `--debug` 可查看更详细的异常调用位置。

## 上线步骤

1. 使用原项目的 openGauss 业务库、Spark 来源表和 Mem0 服务。API 和 Worker 必须使用相同租户、模型标识及向量维度。更新依赖后重启 API，其初始化过程会创建新增表。已有库先按[升级流程](install.md#旧库升级到版本-4)更新。调度建表定义见 [06_schedule.sql](../../db/core/06_schedule.sql)。
2. 停止原租户的旧版 worker-all 和其他定时全量同步。旧进程没有新版本数据库锁。保留原 API 和 Dashboard。切换容器时用 `MEM0_AUTO_WORKER=0` 启动主服务，避免启动本地 Worker。
3. 检查 `config/schedule.yaml`。建议先在测试租户压测。默认每小时最多 720 次画像摘要调用、最多 30 个并行主体。手工同步、外部在线推理和向量服务使用各自资源。按模型实际分配给本 Worker 的额度调整。单个主体串行调用摘要模型，多个主体并行。
4. 在项目根目录按以下方式启动。生产由进程管理器负责重启。首次发布前使用 YAML，首次发布后使用数据库版本。环境变量优先，变量变更需重启进程。调度器默认每 60 秒重新加载，非法配置保留上一有效版本。时区变更需重启。

```bash
make install
MEM0_PROFILE_SCHEDULER=1 .venv/bin/python -m personainsight.workers.scheduler
```

## 首次上线

仅 `MEM0_SOURCE_TENANT` 指定的租户读取 Spark 来源。员工基础数据继续由来源系统维护。首次执行按 `batch_id` 固定近 30 天候选名单，按 Agent、浏览、登录顺序排队，组内最近活动优先。登录用秒或毫秒时间戳，阅读用 type=1 的 update_time 近似，来源时间应提供有效带时区时间。未发布的低活跃用户默认按需生成。需要补齐其他员工时开启 include_other_employees 并更换批次号。已在队列中的用户沿用原批次。

默认工作日 00:00–07:00、周末全天，每周 83 小时。窗口结束停止领取新任务，新模型调用也复核窗口。已派发的调用正常结束。未完成的主体会再次校验版本并从已有同步计划恢复，未落库的推理可能重算。紧急撤回和权限变更优先处理。已有历史批次暂停后保持原进度。

## 原始数据同步与模型任务

定时扫描默认每 10 分钟一轮（`daily.scan_minutes`）。每轮最多 5 个 Worker（`daily.source_workers`），每个 Worker 最多处理 100 个用户（`daily.users_per_worker`）。常规 Spark 增量和首次批量任务共用这 500 个名额。扫描登记所有待处理记录，未轮到的用户保留在队列。每个租户只有调度主实例启动该轮读取。读取阶段不调用模型，也不提前确认上游版本。原始数据暂存完成后，画像与记忆任务仍需等待合并时间、开放时段和资源额度。Agent 即时请求、权限撤回和人工操作保留各自的处理路径。

## 按 UID 限制画像与记忆同步

默认每个租户在任意连续 10 分钟内最多启动 300 个不同 UID 的画像与记忆任务。可在「同步任务 → 调度策略」调整「每 10 分钟模型任务用户上限」，或在首次发布前设置 `config/schedule.yaml` 的 `model.uid_limit_10m`。环境变量 `SYNC_UID_LIMIT_10M` 可覆盖策略，取值为正整数。旧版策略缺少此字段时默认使用 300。

扫描仍会登记全部待处理变更，调度器领取任务时检查额度。已有积压、初始化和日常任务（P0–P6）共用额度。达到上限后，新 UID 留在队列，等待名额释放。最近 10 分钟内同一 UID 跨数据集或重试只占一个名额，最后一次启动满 10 分钟后释放，重启沿用数据库执行记录。紧急撤回等负优先级任务和手动同步不占额度。修改扫描间隔不会改变滚动窗口。

每分钟调度记录的 `uids_last_10m` 和 `uid_limit_10m` 分别表示已使用和配置的额度。并发数、执行时段和模型小时额度仍独立生效。以 1 万个不同 UID 为例，上限 300 至少需要 34 批，过低的上限可能增加逾期。

画像提取和合成会按实际请求字段校验 JSON。响应截断、JSON 无效、缺少必填字段或类型不符时，当前阶段带格式提示再请求一次，计入模型调用额度。再次失败时停止发布并进入原有任务失败处理。诊断只记录字段名和错误类别，不写入模型原文。

启动和每次扫描后，`.runtime/worker.log` 会打印「同步扫描完成」。每分钟的「同步进度」列出当前队列、近一分钟常规派发次数和滚动 UID 额度。用 `bash start_worker.sh --status` 可直接查询当前队列。队列总数等于待同步、运行中和已失败之和。同一用户在两个数据集可有两个任务。待同步中已到执行时间的任务仍受时段、并发、租约和额度限制。逾期与各状态可重叠。

## 日常定时维护

- 每秒处理已认证 Agent 本人发起的 profile 工具查询及本地高优先级撤回。Dashboard 浏览不提权。缺失画像 P0，旧画像有变化 P1，近期使用 Agent 的变化 P2，重要行为 P3，Spark 浏览 P4，初始化 P5/P6。没有有效变化时查询不触发模型。保留原发布校验，未发布或失效的画像不会被直接返回。
- 默认每 10 分钟检查 spark_persona_core_sync_pending_user 和 Spark 的 is_flash 标记。按租户、数据集、用户合并，跟踪最早时限。浏览默认合并 2 小时，最长 4 小时。时限使用首次待处理时间或检索时间，取最早期限。发布后原有版本校验和条件确认保护并发新增的数据。
- 所有模型更新任务共用一张时间表。已有配置优先使用 `daily` 的时间表，仅开启 `initialization` 的旧配置沿用其原时间表。自定义时段按星期 1–7 和起止时间设置，跨天拆段，未覆盖或并发为 0 时暂停。每个时段的并发上限为 `workers × concurrency`，最大为 64，旧配置默认 1 个 Worker。全局并发、进程容量和调用额度仍生效。只有内置策略允许紧急扩容。
- 有待处理的初始化任务时，实时、常规、补偿、初始化按 10/5/5/80 分配，平时按 50/30/10/10。每次调度至少记一份，额外模型调用完成后扣减权重。份额用于公平排队，不提供严格吞吐保证。任务进入时限的 90% 后优先补偿，失败重试受原版本重试保护和调度退避共同约束。最终失败留在队列，排查后用原项目单用户同步工具修复并确认版本。变更产生新版本时重新入队。
- 每分钟写入到期人数及小时用量，在有历史数据时估算未来 15 分钟 P0 容量。00:00、05:00、07:00 核对未确认变更并生成快照。当前只记录 2 小时和 24 小时的到期数。时效取决于实测吞吐量。
- 摘要沿用现有 current_focus、preferences 的输入指纹缓存。浏览兴趣复用已有文章标签和规则，不额外接入文章模型。每个用户的模型消耗以实际尝试次数为准。

## 策略发布与多实例部署

首次上线默认使用 5 个模型 Worker。按上海时区，周一至周五 09:00–18:00 每个 Worker 并发 2 条，其余时间并发 6 条，周六、周日并发 10 条。对应计划上限为 10、30、50 条，全局上限为 50 条。点击色块修改同一组星期共用的参数，在「编辑全部时段与星期」中可拆分时段。已有自定义计划可点击「恢复默认计划」，确认后保存。

显式配置的 `MEM0_SYNC_SUBJECTS` 会限制每个调度进程同时处理的用户任务数。未设置时，首次上线按模型计划和全局上限派发，其他模式默认每进程 4 条。模型调用仍受每分钟、每小时和 Token 额度限制。

管理员在「同步任务 → 调度策略」点击模式卡片选择，保存后等待调度器加载。首次上线为已有用户补齐画像和记忆并持续同步，稳定运行仅处理新变化，自定义可按时段设置模型 Worker 数和单个 Worker 并发数。点击卡片上的「修改」可独立保存该模式的同步参数。未选中的模式保留在当前版本的 `mode_settings` 中。一键停止暂停常规扫描和定时模型调用，保留队列和已发出的请求，权限撤回仍可处理。选择其他模式并保存即可恢复。复制错峰模板不会继承高峰限流。

- 首次发布前各实例读取本地 YAML。可以原样发布，系统在同一事务保留文件快照 v0 并写入 v1。发布后同一租户以 openGauss 中最高版本为准，回滚生成新版本。还原 v0 仅恢复当时的值，不切换回文件管理。页面提供最近 25 个版本。
- GET /site/console/profile-policy 返回当前配置、版本、指纹、历史、环境覆盖字段及调度器上次回执。PUT 同一路径提交 revision、fingerprint 和 config 或 restore。由服务端确定租户与操作者。版本或指纹过期返回 409，需重新加载。数据库主键 (tenant, revision) 防止并发覆盖。
- 多个 API 实例应共享业务库和租户。修改前统一升级 API 和 Worker，检查各实例的环境覆盖。环境变量仍优先于数据库；建议仅保留部署所需的硬限制。调度器每轮加载后将版本、实际值及错误写入 spark_persona_core_schedule_policy_runtime。保存成功仅表示持久化，需结合加载回执、心跳和执行记录判断上线情况。
- 每租户仍由一个调度器持有数据库会话锁。旧版 worker-all 不读取此策略，不得与新调度器同时消费同一来源。启用策略前按上文步骤切换进程。数据库不可用时禁止静默切回本地文件。

## 管理接口

通过已有管理员鉴权访问 `GET /site/console/profile-executions?uid=100001&limit=50`。可选 uid、state、batch、before、limit（1–200）。下一页传回 next_before。服务端从环境读取租户，不接受前端指定租户。

| 返回字段 | 前端用途 |
|---|---|
| items | 执行记录，按 id 倒序。时间字段是 Unix 秒，duration_ms 是毫秒。level_no 为 -1 表示治理任务 |
| items[].source_kind | bootstrap、spark、local、agent、safety、reconcile 或定时 scan、forecast、checkpoint |
| items[].state | running、succeeded、retry_wait、failed、deferred、interrupted、busy、superseded、error |
| items[].details | 提交变更计数、字段名，或定时任务的队列统计。错误仅保存异常类型 |
| queue | 实时待办数、最早入队时间、逾期数，按状态和等级分组，可按 uid 过滤 |
| batches | 本租户最近 20 个批次的总量、剩余和失败人数，失败包含在剩余中 |

执行表 spark_persona_core_schedule_execution 每次尝试一行，调用明细 spark_persona_core_schedule_model_call 保留约两小时，累计调用数保留在执行表。spark_persona_core_schedule_queue 保存当前状态，spark_persona_core_schedule_batch 保存批次，spark_persona_core_profile_user_activity 保存 Agent 最近访问时间。执行历史未自动删除，上线前按留存要求规划归档。该接口仅包含新调度器产生的执行数据。

## 双服务容器

参阅[部署与运行说明](compose.md)。主 Compose 已将定时扫描和任务执行放在同一后端服务中，调度器与执行器分别使用独立进程。旧版独立 Worker 编排仅保留兼容用途，不要同时运行。

## 验证

```bash
.venv/bin/python -m unittest tests.integration.test_profile_schedule
TEST_PROFILE_DB=1 .venv/bin/python -m unittest tests.integration.test_profile_schedule
.venv/bin/python -m tests.unit.test_tasks
```

数据库测试需要演示库、授权的 Spark 测试表和项目本地样例。测试使用独立租户，模拟外部模型与索引服务。生产配额和时效仍需压测。
