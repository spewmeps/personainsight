# Mem0 数据库结构与字段字典

表名已按[版本 3 命名规则](../docs/deployment/install.md#旧库升级到版本-3)更新，字段和数量沿用历史快照。

快照日期 2026-12-25 · 本地 openGauss Lite 8.0.0-RC1 · 数据库 `mem0`

共 **32 张业务表、225 个字段**。其中 `spark2012` 有 2 张源表，`mem0app` 有 30 张应用表。范围包含旧库归档表、运行时创建的向量表和请求正文表，不含引擎系统表、业务行、账号凭证和授权脚本。

[历史建表快照](snapshots/gaussdb-schema.sql) 用于在隔离空库中复现当时的结构。脚本包含两个模式、6 个序列、约束、索引、触发函数、2 个触发器及中文注释。对象由执行账号创建，部署时按环境配置属主和授权。已有同名对象的数据库请勿直接重放。

结构来自运行库的系统目录与 `gs_dump -s`。字段释义依据项目代码补充。脚本在同版本临时空库完成回放，共生成 57 个索引（含主键和唯一约束的支撑索引）。其他版本需要先确认 `vector(1024)`、BM25、PL/pgSQL 和存储参数支持情况，参见 [GaussDB 能力检查](checks/gaussdb_8_218_check.sql)。

新安装和已有库升级请按[安装指南](../docs/deployment/install.md)操作。后端按 [迁移入口](../personainsight-api/src/personainsight/repositories/database.py) 中的版本顺序升级，新增表和运行时生成的表可能与快照不同。

## 按场景找表

| 场景 | 表及用途 |
|---|---|
| 网站源数据 | [`spark_ai_assistant_user_portrait`](#tbl-spark_ai_assistant_user_portrait)　用户画像源表<br>[`spark_ai_assistant_user_portrait_feed`](#tbl-spark_ai_assistant_user_portrait_feed)　用户行为源表 |
| 来源与变更跟踪 | [`spark_site_docs`](#tbl-spark_site_docs)　标准化来源记录<br>[`spark_site_settings`](#tbl-spark_site_settings)　用户级状态和发布清单<br>[`spark_site_revision`](#tbl-spark_site_revision)　用户数据修订号<br>[`spark_site_change_log`](#tbl-spark_site_change_log)　来源变更流水<br>[`spark_memory_sync_state`](#tbl-spark_memory_sync_state)　来源同步进度<br>[`spark_site_pending`](#tbl-spark_site_pending)　待同步主体 |
| 同步发布与检索 | [`spark_memory_compute_state`](#tbl-spark_memory_compute_state)　观察与画像计算进度<br>[`spark_site_jobs`](#tbl-spark_site_jobs)　版本同步任务<br>[`spark_memory_sync_audit`](#tbl-spark_memory_sync_audit)　同步审计流水<br>[`spark_memory_source_ref`](#tbl-spark_memory_source_ref)　记忆证据映射<br>[`spark_memory_delete_task`](#tbl-spark_memory_delete_task)　索引删除补偿<br>[`spark_mem0_site_4945b24d5de5`](#tbl-spark_mem0_site_4945b24d5de5)　Mem0 向量与全文索引 |
| 画像调度与策略 | [`spark_profile_activity`](#tbl-spark_profile_activity)　访问触发信号<br>[`spark_profile_batch`](#tbl-spark_profile_batch)　画像初始化批次<br>[`spark_profile_queue`](#tbl-spark_profile_queue)　用户调度队列<br>[`spark_profile_execution`](#tbl-spark_profile_execution)　调度执行记录<br>[`spark_profile_call`](#tbl-spark_profile_call)　模型调用额度流水<br>[`spark_profile_policy_revision`](#tbl-spark_profile_policy_revision)　调度策略版本<br>[`spark_profile_policy_runtime`](#tbl-spark_profile_policy_runtime)　调度策略运行状态 |
| 请求日志与链路追踪 | [`spark_admin_request_logs`](#tbl-spark_admin_request_logs)　HTTP 请求日志<br>[`spark_site_request_context`](#tbl-spark_site_request_context)　请求业务上下文<br>[`spark_site_request_payload`](#tbl-spark_site_request_payload)　请求和响应正文预览 |
| 管理账号与系统配置 | [`spark_admin_users`](#tbl-spark_admin_users)　后台登录账号<br>[`spark_admin_api_keys`](#tbl-spark_admin_api_keys)　API 密钥登记<br>[`spark_admin_refresh_token_jtis`](#tbl-spark_admin_refresh_token_jtis)　刷新令牌登记<br>[`spark_admin_settings`](#tbl-spark_admin_settings)　服务全局配置 |
| SDK 历史与迁移归档 | [`spark_memory_history`](#tbl-spark_memory_history)　记忆变更历史<br>[`spark_memory_messages`](#tbl-spark_memory_messages)　SDK 短期上下文<br>[`spark_legacy_history`](#tbl-spark_legacy_history)　旧记忆历史归档<br>[`spark_legacy_messages`](#tbl-spark_legacy_messages)　旧消息归档 |

## 常用关联路径

- **查一条行为如何生成记忆**　从网站源表的 `uid` 定位业务用户，再用租户和数据集确定 `owner_id`。以 `spark_site_docs.(owner_id,id)` 对应 `spark_memory_source_ref.(owner_id,source_id)`，用 `memory_id` 找到索引行并核对 `subject`。来源表的行为主键与标准化来源编号可能不同。
- **定位同步延迟**　先比较 `spark_memory_sync_state.source_version` 和 `synced_version`，再核对 `spark_site_pending`、`spark_profile_queue` 和 `spark_site_jobs`。用 `owner_id + version` 关联 `spark_memory_sync_audit`，确认水位是否覆盖目标 `event_no`。
- **定位某次调用**　从 `spark_site_request_context.trace_id` 找到 `request_id`，关联 `spark_admin_request_logs.id`。按相同请求号和租户左连接 `spark_site_request_payload`。同步请求可通过 `task_id` 匹配该主体的任务版本。
- **判断配置是否已生效**　比较同租户 `spark_profile_policy_revision` 最新版本与 `spark_profile_policy_runtime.revision`，并检查运行时覆盖项和加载错误。

下文列出数据库实际约束，其余关联由应用维护。字段表的“可空”仅表示数据库列允许 NULL。“—”表示没有显式默认表达式。时间列注意区分 Unix 秒、毫秒、文本时间和带时区时间戳。

## 网站源数据

业务系统维护画像快照和行为明细。Worker 扫描待同步行，完成发布后按源行版本确认，避免覆盖并发修改。

<a id="tbl-spark_ai_assistant_user_portrait"></a>

### 用户画像源表 · `spark2012.spark_ai_assistant_user_portrait`

**使用场景**　接入用户、更新基本资料或撤销整份画像。

**表的作用**　每个 UID 一行。Worker 将快照拆成基本信息和分类来源记录，按 uid 配对行为表。

[建表语句](snapshots/gaussdb-schema.sql#L656) · 8 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `uid` | `bigint` | 否 | — | 网站业务用户 ID，与后台登录账号 UUID 分开 |
| `w3id` | `character varying` | 否 | — | 企业目录账号，未提供时可为空串 |
| `name` | `character varying` | 否 | — | 用户姓名，未提供时可为空串 |
| `portrait_data` | `jsonb` | 是 | — | 完整画像 JSON，含 identity 与分类数组。兼容历史 messages，和 HTTP 日志分开存储 |
| `is_flash` | `smallint` | 是 | `0` | 同步标记，0 待处理，1 已确认。业务列更新时触发器置 0 |
| `del_flag` | `smallint` | 是 | `0` | 软删除标记，0 有效，1 删除并在同步时撤回 |
| `update_time` | `character varying(255)` | 是 | `(pg_systimestamp())::character varying` | 源行更新时间，以字符串保存，调度按时间解析 |
| `last_login_time` | `bigint` | 是 | — | 上游最近登录时间戳，初始化调度兼容 Unix 秒和毫秒 |

**数据库约束**

- `CHECK ((del_flag = ANY (ARRAY[0, 1])))`
- `CHECK ((is_flash = ANY (ARRAY[0, 1])))`
- `PRIMARY KEY (uid)`

**独立索引**

- `btree (is_flash, uid) · portrait_pending`

**更新触发器**　`portrait_changed` 调用 `spark2012.mark_dirty()`，禁止更换 UID，行为表还禁止更换主键。业务字段更新会重置同步标记，并在更新时间未改变时补写当前时间。

<a id="tbl-spark_ai_assistant_user_portrait_feed"></a>

### 用户行为源表 · `spark2012.spark_ai_assistant_user_portrait_feed`

**使用场景**　接收浏览、评论、收藏等事件及关联对象快照。

**表的作用**　每行表示一次行为。按 uid 汇入用户快照，id 是行为行标识，业务对象可被多次引用。

[建表语句](snapshots/gaussdb-schema.sql#L717) · 10 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | — | 源行为主键，样本导入使用负数 |
| `uid` | `bigint` | 否 | — | 网站业务用户 ID，与后台登录账号 UUID 分开 |
| `update_time` | `character varying(255)` | 是 | `(pg_systimestamp())::character varying` | 源行更新时间，以字符串保存，调度按时间解析 |
| `is_flash` | `smallint` | 是 | `0` | 同步标记，0 待处理，1 已确认。业务列更新时触发器置 0 |
| `del_flag` | `smallint` | 是 | `0` | 软删除标记，0 有效，1 删除并在同步时撤回 |
| `type` | `smallint` | 是 | — | 1 浏览、2 评论、3 收藏、4 点赞、5 发布、6 分享、7 火花奖、8 难题揭榜、9 根技术领军或成员、10 技术货架负责人、11 创新先锋 |
| `uni_entity_id` | `character varying(255)` | 是 | — | 关联实体编号，例如文章、帖子或项目编号 |
| `source_id` | `character varying(255)` | 是 | — | 上游原始记录编号，供迁移和来源追溯 |
| `feed_data` | `jsonb` | 是 | — | 结构化行为及实体快照，可含发生时间、分类和原始编号 |
| `entity_context` | `character varying(255)` | 是 | — | 行为上下文，最多 255 字符，保存标题、摘要、评论或职责等，不含文章正文 |

**数据库约束**

- `CHECK ((del_flag = ANY (ARRAY[0, 1])))`
- `CHECK ((is_flash = ANY (ARRAY[0, 1])))`
- `CHECK (((type >= 1) AND (type <= 11)))`
- `PRIMARY KEY (id)`

**独立索引**

- `btree (is_flash, uid) · portrait_feed_pending`
- `btree (uid, id) · portrait_feed_uid`

**更新触发器**　`feed_changed` 调用 `spark2012.mark_dirty()`，禁止更换 UID，行为表还禁止更换主键。业务字段更新会重置同步标记，并在更新时间未改变时补写当前时间。

## 来源与变更跟踪

按 owner_id 分隔用户数据。写入来源时更新修订号与变更日志，调度器据此安排后续同步。

<a id="tbl-spark_site_docs"></a>

### 标准化来源记录 · `mem0app.spark_site_docs`

**使用场景**　查看原始数据、行为时间线和画像证据。

**表的作用**　一行保存一个当前来源。业务发生时间通常取正文中的 occurred_at，录入时间取首条变更日志。

[建表语句](snapshots/gaussdb-schema.sql#L523) · 4 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `id` | `text` | 否 | — | 来源 ID，如 profile、event、activity 或 chat 前缀的编号 |
| `body` | `text` | 否 | — | JSON 文本，保存规范化后的来源内容与业务属性 |
| `ordinal` | `bigint` | 否 | `nextval('site_docs_ordinal_seq'::regclass)` | 全表递增的写入序号，同一时间下用于稳定排序 |

**数据库约束**

- `PRIMARY KEY (owner_id, id)`

<a id="tbl-spark_site_settings"></a>

### 用户级状态和发布清单 · `mem0app.spark_site_settings`

**使用场景**　恢复实例、检查撤回范围或核对已发布版本。

**表的作用**　每个主体按键存储内部状态，读取时同时限定 owner_id 和 key。

[建表语句](snapshots/gaussdb-schema.sql#L626) · 3 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `key` | `text` | 否 | — | 状态键，如 instance、published、blocked、withdrawn、spark_keys |
| `value` | `text` | 否 | — | JSON 编码的值，类型依键而定。published 包含版本和记忆清单 |

**数据库约束**

- `PRIMARY KEY (owner_id, key)`

<a id="tbl-spark_site_revision"></a>

### 用户数据修订号 · `mem0app.spark_site_revision`

**使用场景**　并发写入时加锁，查询结束时检查数据是否变化。

**表的作用**　每个主体一行。写入事务锁定该行，业务变更递增修订号。

[建表语句](snapshots/gaussdb-schema.sql#L615) · 2 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `revision` | `bigint` | 否 | `0` | 单调递增的修订计数，与同步任务版本摘要分开 |

**数据库约束**

- `PRIMARY KEY (owner_id)`

<a id="tbl-spark_site_change_log"></a>

### 来源变更流水 · `mem0app.spark_site_change_log`

**使用场景**　排查某条来源何时写入、修改、撤回和确认。

**表的作用**　每次来源变更追加一行，来源版本唯一约束防止重复应用。同一主体的最大事件号构成同步水位。

[建表语句](snapshots/gaussdb-schema.sql#L486) · 8 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `event_no` | `bigint` | 否 | `nextval('site_change_log_event_no_seq'::regclass)` | 全局递增事件号，用于确定处理边界 |
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `source_id` | `text` | 否 | — | 主体内的来源记录 ID，对应 spark_site_docs.id，删除后可保留该编号 |
| `source_version` | `bigint` | 否 | — | 该来源的变更版本，从 1 开始递增 |
| `operation` | `text` | 否 | — | 操作类型 INSERT、UPDATE 或 DELETE |
| `checksum` | `text` | 否 | — | 变更内容摘要，用于识别同版本重复提交或冲突 |
| `created_at` | `timestamp with time zone` | 是 | `pg_systimestamp()` | 变更入库时间，历史迁移可能使用回填时间 |
| `confirmed_at` | `timestamp with time zone` | 是 | — | 同步确认时间，空值表示尚未确认 |

**数据库约束**

- `PRIMARY KEY (event_no)`
- `UNIQUE (owner_id, source_id, source_version)`

**独立索引**

- `btree (owner_id, event_no) · change_by_owner`
- `btree (owner_id, created_at) · changes_by_time`

<a id="tbl-spark_memory_sync_state"></a>

### 来源同步进度 · `mem0app.spark_memory_sync_state`

**使用场景**　定位尚未发布的新增、更新或删除。

**表的作用**　每个主体和来源保留一行最新进度，来源版本与已同步版本不同表示仍有变更。

[建表语句](snapshots/gaussdb-schema.sql#L252) · 5 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `source_id` | `text` | 否 | — | 主体内的来源记录 ID，对应 spark_site_docs.id，删除后可保留该编号 |
| `source_version` | `bigint` | 否 | — | 当前来源版本 |
| `synced_version` | `bigint` | 否 | `0` | 已确认到的版本，初始为 0 |
| `deleted` | `boolean` | 否 | `false` | 最新变更是否为删除，保留删除进度以防旧数据恢复 |

**数据库约束**

- `PRIMARY KEY (owner_id, source_id)`

<a id="tbl-spark_site_pending"></a>

### 待同步主体 · `mem0app.spark_site_pending`

**使用场景**　来源变化后通知调度器。

**表的作用**　每个主体最多一条待办。同一主体的多次变化合并处理，保留更紧急的优先级。

[建表语句](snapshots/gaussdb-schema.sql#L573) · 3 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `changed_at` | `timestamp without time zone` | 否 | — | 最近触发时间，以 UTC 写入无时区时间列 |
| `priority` | `integer` | 否 | `1` | 0 撤回或权限变化，1 常规变化，2 维护对账。数值越小越优先 |

**数据库约束**

- `PRIMARY KEY (owner_id)`

## 同步发布与检索

同步任务按版本生成索引。通过来源引用核对证据，通过审计记录和补偿任务检查发布是否完成。

<a id="tbl-spark_memory_compute_state"></a>

### 观察与画像计算进度 · `mem0app.spark_memory_compute_state`

**使用场景**　按用户判断一项观察或画像是否需要重新计算，定位过期、失败或尚待发布的结果。

**表的作用**　保存各对象最近成功发布时的输入、输出摘要和事件水位。首次成功后才建行。未发布的来源变更仍由 `spark_site_change_log` 和 `spark_site_pending` 跟踪。详见[增量设计](../docs/design/memory-extension-design.md)。

[建表语句](snapshots/gaussdb-schema.sql#L1324) · [已有库增量脚本](init/memory_compute_state.sql) · 11 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户主体键，关联 spark_site_revision，删除主体时级联清理 |
| `object_type` | `text` | 否 | — | 计算对象类型，observation 观察方向或 profile 画像 |
| `object_code` | `text` | 否 | — | 配置中的稳定对象编码，独立于显示名称 |
| `rule_version` | `integer` | 否 | — | 最近成功使用的规则版本 |
| `input_hash` | `text` | 否 | — | 有效输入、规则和相关运行参数的摘要 |
| `output_hash` | `text` | 否 | — | 结果文本、主题和证据引用的摘要 |
| `last_event_no` | `bigint` | 否 | — | 该对象上次成功计算包含的来源事件水位 |
| `last_compute_at` | `timestamptz` | 否 | `current_timestamp` | 该对象最近成功计算时间 |
| `next_compute_at` | `timestamptz` | 是 | — | 下次时间窗口或证据有效性变化的业务时间，可为空 |
| `dirty` | `boolean` | 否 | `false` | 该对象是否需要重算，未分派的来源变化由 spark_site_pending 管理 |
| `status` | `text` | 否 | — | 对象状态，pending 待计算、running 计算中、succeeded 成功、failed 失败 |

**数据库约束**

- 联合主键为 `(owner_id, object_type, object_code)`。外键 `owner_id` 引用 `spark_site_revision(owner_id)`，删除主体时级联删除。
- `rule_version` 必须大于零。类型和状态受字段表所列枚举约束。
- 部分索引 `memory_compute_due(next_compute_at, owner_id)` 只收录有下次计算时间的行，供调度器查找到期主体。

<a id="tbl-spark_site_jobs"></a>

### 版本同步任务 · `mem0app.spark_site_jobs`

**使用场景**　查看某个版本的执行状态与重试计划。

**表的作用**　每个主体和版本一行，同版本重试更新原任务。

[建表语句](snapshots/gaussdb-schema.sql#L556) · 8 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `version` | `text` | 否 | — | 同步版本摘要，由主体、可见来源、时间边界和模型配置等共同决定 |
| `state` | `text` | 是 | — | 执行状态，如 queued、running、succeeded、retry_wait、failed、superseded |
| `attempt` | `integer` | 是 | — | 该版本尝试次数 |
| `next_retry` | `double precision` | 是 | — | 下次允许重试的 Unix 秒，0 表示无延迟 |
| `error` | `text` | 是 | — | 最近一次失败信息 |
| `created_at` | `timestamp with time zone` | 是 | `pg_systimestamp()` | 任务首次创建时间，早期记录可能缺失 |
| `updated_at` | `timestamp with time zone` | 是 | `pg_systimestamp()` | 最近一次任务状态更新时间 |

**数据库约束**

- `PRIMARY KEY (owner_id, version)`

<a id="tbl-spark_memory_sync_audit"></a>

### 同步审计流水 · `mem0app.spark_memory_sync_audit`

**使用场景**　复盘发布、对账或失败经过。

**表的作用**　一次同步可留下多条阶段记录，按 audit_id 查看顺序。

[建表语句](snapshots/gaussdb-schema.sql#L215) · 8 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `audit_id` | `bigint` | 否 | `nextval('memory_sync_audit_audit_id_seq'::regclass)` | 自增审计编号 |
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `version` | `text` | 否 | — | 同步版本摘要，由主体、可见来源、时间边界和模型配置等共同决定 |
| `watermark` | `bigint` | 否 | — | 本次处理覆盖的最大变更事件号，空历史取 0 |
| `state` | `text` | 否 | — | 审计阶段或结果，如 verified、published、succeeded、failed |
| `counters` | `text` | 否 | — | JSON 计数，包含新增、更新、删除和保留数量 |
| `error` | `text` | 是 | — | 失败原因，正常时可为空 |
| `created_at` | `timestamp with time zone` | 是 | `pg_systimestamp()` | 本行写入时间，带时区 |

**数据库约束**

- `PRIMARY KEY (audit_id)`

**独立索引**

- `btree (owner_id, audit_id) · audit_by_owner`
- `btree (owner_id, created_at) · audit_by_time`

<a id="tbl-spark_memory_source_ref"></a>

### 记忆证据映射 · `mem0app.spark_memory_source_ref`

**使用场景**　从记忆查来源，或从来源反查受影响的记忆。

**表的作用**　每行关联一条来源与一条记忆，支持多对多追溯和增量更新。

[建表语句](snapshots/gaussdb-schema.sql#L202) · 4 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `source_id` | `text` | 否 | — | 主体内的来源记录 ID，对应 spark_site_docs.id，删除后可保留该编号 |
| `memory_id` | `text` | 否 | — | 已发布的记忆 ID，关联索引表 id |
| `knowledge_level` | `text` | 否 | — | 知识层级，fact 事实、memory 记忆、observation 观察、profile 画像 |

**数据库约束**

- `PRIMARY KEY (owner_id, source_id, memory_id)`

**独立索引**

- `btree (owner_id, memory_id) · ref_by_memory`

<a id="tbl-spark_memory_delete_task"></a>

### 索引删除补偿 · `mem0app.spark_memory_delete_task`

**使用场景**　撤回来源后检查索引删除是否完成。

**表的作用**　按主体和记忆编号跟踪待删除对象，未完成的操作可重试。

[建表语句](snapshots/gaussdb-schema.sql#L188) · 5 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `subject` | `text` | 否 | — | 索引主体标识，包含 UID、数据集和实例摘要，重建实例后会变化 |
| `memory_id` | `text` | 否 | — | 需要移除的索引记忆 ID |
| `created_at` | `timestamp with time zone` | 是 | `pg_systimestamp()` | 补偿任务创建时间 |
| `completed_at` | `timestamp with time zone` | 是 | — | 实际完成时间，空值表示待处理 |

**数据库约束**

- `PRIMARY KEY (owner_id, memory_id)`

<a id="tbl-spark_mem0_site_4945b24d5de5"></a>

### Mem0 向量与全文索引 · `mem0app.spark_mem0_site_4945b24d5de5`

**使用场景**　执行语义检索、关键词检索和时间过滤。

**表的作用**　每行是一条可检索的记忆。表名取自当前集合，其他部署应核对 collection_name。正文使用 BM25，向量用于相似度计算。

[建表语句](snapshots/gaussdb-schema.sql#L172) · 7 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `character varying(128)` | 否 | — | 记忆唯一编号，与证据映射及历史表中的 memory_id 关联 |
| `subject` | `text` | 是 | — | 索引主体标识，包含 UID、数据集和实例摘要，重建实例后会变化 |
| `day_key` | `integer` | 是 | — | 北京时间日期整数 YYYYMMDD，优先取 event_day，其次取 evidence_end_day |
| `event_ms` | `bigint` | 否 | — | 事件 Unix 毫秒，缺失时写 0，用于排序和翻页 |
| `payload` | `jsonb` | 否 | — | 记忆 JSON，含 data、user_id、知识层级及其他检索元数据 |
| `embedding` | `vector(1024)` | 否 | — | 1024 维稠密向量，写入维度须与嵌入模型一致 |
| `body` | `text` | 否 | — | 全文检索文本，由 data 与不重复的 text_lemmatized 拼接 |

**数据库约束**

- `PRIMARY KEY (id)`

**独立索引**

- `bm25 (body) WITH (dict_path=DEFAULT) · spark_mem0_site_4945b24d5de5_bm`
- `btree (subject, day_key) · spark_mem0_site_4945b24d5de5_scope`

## 画像调度与策略

调度器将访问、数据变化和初始化信号合并到用户队列，按优先级和预算派发。执行记录与调用配额分别统计。

<a id="tbl-spark_profile_activity"></a>

### 访问触发信号 · `mem0app.spark_profile_activity`

**使用场景**　识别自上次处理后再次访问的用户。

**表的作用**　每个主体一行，accessed 大于 consumed 时存在未消费信号。

[建表语句](snapshots/gaussdb-schema.sql#L302) · 3 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `accessed` | `double precision` | 否 | — | 最近一次记录的访问时间，Unix 秒 |
| `consumed` | `double precision` | 否 | `0` | 已消费到的访问时间，Unix 秒，默认 0 |

**数据库约束**

- `PRIMARY KEY (owner_id)`

**独立索引**

- `btree (accessed) · profile_dirty_agent WHERE (accessed > consumed)`

<a id="tbl-spark_profile_batch"></a>

### 画像初始化批次 · `mem0app.spark_profile_batch`

**使用场景**　防止同一租户重复初始化同一批用户。

**表的作用**　创建批次时确定入队范围，按租户与批次号识别已建批次。

[建表语句](snapshots/gaussdb-schema.sql#L314) · 4 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `tenant` | `text` | 否 | — | 租户标识，用于隔离不同站点的记录 |
| `batch` | `text` | 否 | — | 策略指定的初始化批次号 |
| `started` | `double precision` | 是 | — | 批次启动时间，Unix 秒 |
| `total` | `bigint` | 是 | `0` | 该批首次实际插入队列的用户数 |

**数据库约束**

- `PRIMARY KEY (tenant, batch)`

<a id="tbl-spark_profile_queue"></a>

### 用户调度队列 · `mem0app.spark_profile_queue`

**使用场景**　安排增量刷新、紧急撤回、初始化及失败重试。

**表的作用**　每个主体一行。调度器综合可执行时间、完成期限、优先级和通道预算领取任务。

[建表语句](snapshots/gaussdb-schema.sql#L418) · 17 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `owner_id` | `text` | 否 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `tenant` | `text` | 否 | — | 租户标识，用于隔离不同站点的记录 |
| `uid` | `text` | 否 | — | 网站业务用户 ID，与后台登录账号 UUID 分开 |
| `dataset` | `text` | 否 | — | 数据集，extended 为扩展集，baseline 为基线集 |
| `level_no` | `integer` | 否 | — | 调度优先级编号，5、6 用于初始化，负值可表示紧急处理 |
| `source_kind` | `text` | 否 | — | 信号来源，如 bootstrap 表示初始化 |
| `batch` | `text` | 是 | — | 关联初始化批次号，日常任务可为空 |
| `group_no` | `integer` | 是 | `0` | 初始化分组，0 近期访问助手、1 近期浏览、2 其余用户 |
| `first_seen` | `double precision` | 否 | — | 合并窗口内最早信号时间，Unix 秒 |
| `last_seen` | `double precision` | 否 | — | 最新信号时间，Unix 秒 |
| `due` | `double precision` | 是 | — | 计划完成期限，Unix 秒，可为空 |
| `ready` | `double precision` | 否 | — | 合并等待结束后最早可执行时间，Unix 秒 |
| `retry_at` | `double precision` | 是 | `0` | 失败后下次可尝试时间，Unix 秒 |
| `failures` | `integer` | 是 | `0` | 累计失败次数，决定退避延时 |
| `state` | `text` | 是 | `'queued'::text` | 排队或执行状态，如 queued、running |
| `signal_key` | `text` | 是 | — | 触发信号的标识，用于区分来源变化 |
| `activity` | `double precision` | 是 | `0` | 初始化排序用的最近活跃时间，取访问、浏览、登录时间最大值，Unix 秒 |

**数据库约束**

- `PRIMARY KEY (owner_id)`

**独立索引**

- `btree (tenant, state, level_no, due, group_no, activity) · profile_due`
- `btree (tenant, state, due, group_no, activity DESC, first_seen, owner_id) · profile_init_order WHERE (level_no >= 5)`

<a id="tbl-spark_profile_execution"></a>

### 调度执行记录 · `mem0app.spark_profile_execution`

**使用场景**　查看定时扫描或单个用户任务的耗时、结果及超期情况。

**表的作用**　每次执行保留独立记录。定时器记录可以没有用户，用户任务按版本关联同步任务。

[建表语句](snapshots/gaussdb-schema.sql#L339) · 20 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | `nextval('profile_execution_id_seq'::regclass)` | 自增执行编号 |
| `tenant` | `text` | 否 | — | 租户标识，用于隔离不同站点的记录 |
| `owner_id` | `text` | 是 | — | 用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成 |
| `uid` | `text` | 是 | — | 网站业务用户 ID，与后台登录账号 UUID 分开 |
| `dataset` | `text` | 是 | — | 数据集，extended 为扩展集，baseline 为基线集 |
| `batch` | `text` | 是 | — | 所属初始化批次编号 |
| `lane` | `text` | 是 | — | 调度通道，如 normal 或 initialization |
| `level_no` | `integer` | 是 | — | 执行时的调度优先级编号 |
| `source_kind` | `text` | 是 | — | 触发本次执行的信号或定时任务类型 |
| `mode` | `text` | 是 | — | 本次使用的处理模式，取自日常或初始化策略 |
| `state` | `text` | 是 | — | 执行状态，如 running、succeeded、error、interrupted |
| `first_seen` | `double precision` | 是 | — | 首次接收信号时间，Unix 秒 |
| `due` | `double precision` | 是 | — | 计划完成期限，Unix 秒 |
| `started` | `double precision` | 否 | — | 执行开始时间，Unix 秒 |
| `finished` | `double precision` | 是 | — | 执行结束时间，Unix 秒，执行中可为空 |
| `version` | `text` | 是 | — | 关联的同步版本摘要 |
| `attempt` | `integer` | 是 | — | 本次为第几次尝试 |
| `calls` | `integer` | 是 | `0` | 本次执行已预留的模型调用次数 |
| `error` | `text` | 是 | — | 执行异常摘要 |
| `details` | `text` | 是 | — | 执行结果或诊断信息，按任务类型解析 |

**数据库约束**

- `PRIMARY KEY (id)`

**独立索引**

- `btree (tenant, batch, id) · profile_batch_runs`
- `btree (tenant, finished) · profile_p0_service WHERE ((level_no = 0) AND (state = 'succeeded'::text))`
- `btree (tenant, id) · profile_runs`
- `btree (tenant, uid, id) · profile_user_runs`

<a id="tbl-spark_profile_call"></a>

### 模型调用额度流水 · `mem0app.spark_profile_call`

**使用场景**　按滚动一小时窗口控制调用量。

**表的作用**　每次预留模型调用额度写入一行。该表没有主键，只记录调用计量信息。

[建表语句](snapshots/gaussdb-schema.sql#L327) · 3 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `tenant` | `text` | 是 | — | 租户标识，用于隔离不同站点的记录 |
| `execution_id` | `bigint` | 是 | — | 逻辑关联 spark_profile_execution.id |
| `started` | `double precision` | 是 | — | 预留调用额度的时间，Unix 秒 |

**数据库约束**

无主键、唯一约束、检查约束或外键。

**独立索引**

- `btree (tenant, started) · profile_call_time`

<a id="tbl-spark_profile_policy_revision"></a>

### 调度策略版本 · `mem0app.spark_profile_policy_revision`

**使用场景**　审计策略发布及恢复历史。

**表的作用**　每次发布追加新版本，恢复旧配置也生成新版本，版本 0 保存初始文件配置。

[建表语句](snapshots/gaussdb-schema.sql#L388) · 6 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `tenant` | `text` | 否 | — | 租户标识，用于隔离不同站点的记录 |
| `revision` | `bigint` | 否 | — | 租户内策略版本号 |
| `config_text` | `text` | 否 | — | 该版本的完整策略 JSON 文本 |
| `actor` | `text` | 否 | — | 提交配置的管理员或调用身份 |
| `saved_at` | `double precision` | 否 | — | 版本保存时间，Unix 秒 |
| `restored_from` | `bigint` | 是 | — | 恢复时所用的历史版本号，普通发布为空 |

**数据库约束**

- `PRIMARY KEY (tenant, revision)`

<a id="tbl-spark_profile_policy_runtime"></a>

### 调度策略运行状态 · `mem0app.spark_profile_policy_runtime`

**使用场景**　核对已发布版本与 Worker 实际加载的配置。

**表的作用**　每租户一行，由 Worker 回报最近检查结果。

[建表语句](snapshots/gaussdb-schema.sql#L403) · 6 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `tenant` | `text` | 否 | — | 租户标识，用于隔离不同站点的记录 |
| `revision` | `bigint` | 否 | — | 当前加载的策略版本号 |
| `config_text` | `text` | 否 | — | 实际生效策略的 JSON 文本 |
| `checked_at` | `double precision` | 否 | — | 上次检查时间，Unix 秒 |
| `error` | `text` | 是 | — | 加载或校验异常 |
| `overrides` | `text` | 否 | — | 环境配置覆盖项的 JSON 文本 |

**数据库约束**

- `PRIMARY KEY (tenant)`

## 请求日志与链路追踪

按 spark_admin_request_logs.id 关联请求上下文和正文预览。统计请求次数、成功率和耗时只需日志主表，查看业务归属再连接上下文。

<a id="tbl-spark_admin_request_logs"></a>

### HTTP 请求日志 · `mem0app.spark_admin_request_logs`

**使用场景**　分析接口访问量、响应状态和延迟。

**表的作用**　一条 HTTP 请求对应一个 UUID。使用左连接读取上下文，保留缺少主体或历史扩展信息的记录。

[建表语句](snapshots/gaussdb-schema.sql#L458) · 7 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `uuid` | 否 | — | 请求日志 UUID，连接两张扩展表的 request_id |
| `method` | `character varying(16)` | 否 | — | HTTP 方法，如 GET、POST、PUT、DELETE |
| `path` | `character varying(512)` | 否 | — | 接口路径，不含查询字符串 |
| `status_code` | `integer` | 否 | — | HTTP 响应码，控制台以 2xx 统计成功 |
| `latency_ms` | `double precision` | 否 | — | 服务端测得的请求耗时，单位毫秒 |
| `auth_type` | `character varying(32)` | 否 | — | 认证方式，如 bearer、api_key、admin_api_key、none |
| `created_at` | `timestamp with time zone` | 否 | — | 本行写入时间，带时区 |

**数据库约束**

- `PRIMARY KEY (id)`

<a id="tbl-spark_site_request_context"></a>

### 请求业务上下文 · `mem0app.spark_site_request_context`

**使用场景**　按用户、同步任务或 Trace ID 排查问题。

**表的作用**　补充 HTTP 请求与业务主体、同步版本的关系。与 spark_admin_request_logs 同事务写入，二者由应用关联。

[建表语句](snapshots/gaussdb-schema.sql#L585) · 8 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `request_id` | `uuid` | 否 | — | 对应 spark_admin_request_logs.id 的 UUID |
| `trace_id` | `text` | 否 | — | 返回给调用方的 X-Request-ID，用于跨日志查询 |
| `subject` | `text` | 是 | — | 索引主体标识，包含 UID、数据集和实例摘要，重建实例后会变化 |
| `business_user_id` | `text` | 是 | — | 从有效主体中提取的业务 UID，归属未知时为空 |
| `dataset` | `text` | 是 | — | 数据集，extended 为扩展集，baseline 为基线集 |
| `request_type` | `text` | 否 | — | 按任务标记、请求方法与路径判定的同步、查询、写入、更新或删除 |
| `task_id` | `text` | 是 | — | 同步版本标识，来自校验后的 X-Site-Task，可关联同一任务的多次请求 |
| `created_at` | `timestamp with time zone` | 是 | `pg_systimestamp()` | 本行写入时间，带时区 |

**数据库约束**

- `PRIMARY KEY (request_id)`

**独立索引**

- `btree (task_id) · site_request_by_task`
- `btree (subject, created_at) · site_request_by_user`

<a id="tbl-spark_site_request_payload"></a>

### 请求和响应正文预览 · `mem0app.spark_site_request_payload`

**使用场景**　管理员查看单次接口调用的输入与输出。

**表的作用**　按租户和请求号读取。仅适用于采集范围内的 HTTP 请求，不记录 Agent 内部执行过程。历史请求可能没有对应行。

[建表语句](snapshots/gaussdb-schema.sql#L602) · 4 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `request_id` | `uuid` | 否 | — | 外键引用 spark_site_request_context.request_id，删除上下文时级联删除预览 |
| `tenant` | `text` | 否 | — | 租户标识，用于隔离不同站点的记录 |
| `request_input` | `text` | 否 | — | 脱敏后的查询参数及 JSON 请求体预览，重复参数保留为数组 |
| `response_output` | `text` | 否 | — | 脱敏后的 JSON 响应预览，超限、非 JSON 或空响应显示相应提示 |

**数据库约束**

- `FOREIGN KEY (request_id) REFERENCES spark_site_request_context(request_id) ON DELETE CASCADE`
- `PRIMARY KEY (request_id)`

## 管理账号与系统配置

后台账号用 spark_admin_users.id 标识。网站画像主体使用业务 UID，不能直接拿 spark_admin_users.id 与网站 UID 连接。

<a id="tbl-spark_admin_users"></a>

### 后台登录账号 · `mem0app.spark_admin_users`

**使用场景**　管理员登录、授权和账号管理。

**表的作用**　每个后台账号一行。唯一索引限制重复邮箱，并限制 admin 角色最多一行。

[建表语句](snapshots/gaussdb-schema.sql#L638) · 7 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `uuid` | 否 | — | 后台账号 UUID |
| `name` | `character varying(255)` | 否 | — | 账号显示名 |
| `email` | `character varying(255)` | 否 | — | 登录邮箱，唯一索引约束 |
| `password_hash` | `text` | 否 | — | 密码哈希，不保存明文密码 |
| `role` | `character varying(20)` | 否 | — | 后台权限角色，例如 admin |
| `created_at` | `timestamp with time zone` | 否 | — | 账号创建时间 |
| `last_login_at` | `timestamp with time zone` | 是 | — | 最近一次登录时间，尚无登录时可为空 |

**数据库约束**

- `PRIMARY KEY (id)`

**独立索引**

- `btree (email) · ix_users_email（唯一）`
- `btree (role) · only_admin（唯一） WHERE ((role)::text = 'admin'::text)`

<a id="tbl-spark_admin_api_keys"></a>

### API 密钥登记 · `mem0app.spark_admin_api_keys`

**使用场景**　创建、识别、撤销接口访问凭证。

**表的作用**　每把后台签发的密钥一行，凭证归属通过 created_by 关联后台账号。

[建表语句](snapshots/gaussdb-schema.sql#L77) · 8 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `uuid` | 否 | — | 密钥记录 UUID |
| `key_prefix` | `character varying(12)` | 否 | — | 密钥前缀，用于识别和缩小匹配范围 |
| `key_hash` | `text` | 否 | — | 用于验证提交密钥的哈希值 |
| `label` | `character varying(255)` | 否 | — | 管理界面显示的密钥名称 |
| `created_by` | `uuid` | 否 | — | 签发账号 UUID，引用 spark_admin_users.id，账号删除时级联清理 |
| `last_used_at` | `timestamp with time zone` | 是 | — | 最近一次使用时间 |
| `revoked_at` | `timestamp with time zone` | 是 | — | 撤销时间，未撤销为空 |
| `created_at` | `timestamp with time zone` | 否 | — | 签发时间 |

**数据库约束**

- `FOREIGN KEY (created_by) REFERENCES spark_admin_users(id) ON DELETE CASCADE`
- `PRIMARY KEY (id)`

<a id="tbl-spark_admin_refresh_token_jtis"></a>

### 刷新令牌登记 · `mem0app.spark_admin_refresh_token_jtis`

**使用场景**　检查登录续期时令牌是否已使用或过期。

**表的作用**　按令牌唯一编号跟踪使用状态。删除用户时由外键级联清理。

[建表语句](snapshots/gaussdb-schema.sql#L444) · 5 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `jti` | `uuid` | 否 | — | 刷新令牌的唯一标识，不保存完整令牌 |
| `user_id` | `uuid` | 否 | — | 所属后台账号 UUID，引用 spark_admin_users.id |
| `expires_at` | `timestamp with time zone` | 否 | — | 令牌过期时间 |
| `used_at` | `timestamp with time zone` | 是 | — | 该令牌被使用的时间，未使用为空 |
| `created_at` | `timestamp with time zone` | 否 | — | 令牌登记时间 |

**数据库约束**

- `FOREIGN KEY (user_id) REFERENCES spark_admin_users(id) ON DELETE CASCADE`
- `PRIMARY KEY (jti)`

<a id="tbl-spark_admin_settings"></a>

### 服务全局配置 · `mem0app.spark_admin_settings`

**使用场景**　读取管理端保存的服务和模型设置。

**表的作用**　以配置键保存服务级设置。与按主体隔离的 spark_site_settings 分开管理。

[建表语句](snapshots/gaussdb-schema.sql#L474) · 3 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `key` | `character varying(255)` | 否 | — | 配置项名称 |
| `value` | `text` | 否 | — | 序列化的设置内容，可能含敏感配置 |
| `updated_at` | `timestamp with time zone` | 否 | — | 最后更新时间 |

**数据库约束**

- `PRIMARY KEY (key)`

## SDK 历史与迁移归档

当前 SDK 使用 spark_memory_history 和 spark_memory_messages。legacy 表保存旧 SQLite 数据迁移结果，排查历史时须同时限定来源范围与记录 ID。

<a id="tbl-spark_memory_history"></a>

### 记忆变更历史 · `mem0app.spark_memory_history`

**使用场景**　查询指定记忆的历史版本。

**表的作用**　记录 SDK 写入的单次记忆变化，按创建时间、更新时间和序号排序。

[建表语句](snapshots/gaussdb-schema.sql#L94) · 11 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `text` | 否 | — | 历史事件 ID |
| `memory_id` | `text` | 是 | — | 对应记忆的 ID，一条记忆可有多个事件 |
| `old_memory` | `text` | 是 | — | 变化前的记忆文本，新增时可为空 |
| `new_memory` | `text` | 是 | — | 变化后的记忆文本，删除时可为空 |
| `event` | `text` | 是 | — | SDK 事件类型，如 ADD、UPDATE、DELETE |
| `created_at` | `text` | 是 | — | SDK 记录的创建时间文本 |
| `updated_at` | `text` | 是 | — | SDK 记录的更新时间文本 |
| `is_deleted` | `integer` | 是 | — | 删除标记，1 表示已删除，0 表示未删除 |
| `actor_id` | `text` | 是 | — | 执行者标识，由 SDK 提供 |
| `role` | `text` | 是 | — | 执行者或消息的角色信息 |
| `ordinal` | `bigint` | 否 | `nextval('history_ordinal_seq'::regclass)` | 自增插入顺序，在时间相同时确定先后 |

**数据库约束**

- `PRIMARY KEY (id)`

**独立索引**

- `btree (memory_id) · history_by_memory`

<a id="tbl-spark_memory_messages"></a>

### SDK 短期上下文 · `mem0app.spark_memory_messages`

**使用场景**　SDK 恢复同一会话最近的消息。

**表的作用**　按 session_scope 分隔，当前写入实现每个范围仅保留最近 10 条。请求日志单独存储。

[建表语句](snapshots/gaussdb-schema.sql#L266) · 7 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `id` | `text` | 否 | — | 消息 ID |
| `session_scope` | `text` | 是 | — | SDK 会话隔离键，同一范围内按序号取最近消息 |
| `role` | `text` | 是 | — | 发送方角色 |
| `content` | `text` | 是 | — | 消息文本 |
| `name` | `text` | 是 | — | 可选的发送方名称 |
| `created_at` | `text` | 是 | — | 消息创建时间文本 |
| `ordinal` | `bigint` | 否 | `nextval('messages_ordinal_seq'::regclass)` | 自增写入顺序，用于截取最近 10 条 |

**数据库约束**

- `PRIMARY KEY (id)`

**独立索引**

- `btree (session_scope, ordinal) · messages_by_session`

<a id="tbl-spark_legacy_history"></a>

### 旧记忆历史归档 · `mem0app.spark_legacy_history`

**使用场景**　核对 SQLite 迁移前后的历史事件。

**表的作用**　保留原历史字段，增加 scope 以区分旧库中相同的事件 ID。

[建表语句](snapshots/gaussdb-schema.sql#L134) · 12 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `scope` | `text` | 否 | — | 迁移来源 SQLite 文件名去掉扩展名后的标识 |
| `id` | `text` | 否 | — | 历史事件 ID |
| `memory_id` | `text` | 是 | — | 对应记忆的 ID，一条记忆可有多个事件 |
| `old_memory` | `text` | 是 | — | 变化前的记忆文本，新增时可为空 |
| `new_memory` | `text` | 是 | — | 变化后的记忆文本，删除时可为空 |
| `event` | `text` | 是 | — | SDK 事件类型，如 ADD、UPDATE、DELETE |
| `created_at` | `text` | 是 | — | SDK 记录的创建时间文本 |
| `updated_at` | `text` | 是 | — | SDK 记录的更新时间文本 |
| `is_deleted` | `integer` | 是 | — | 删除标记，1 表示已删除，0 表示未删除 |
| `actor_id` | `text` | 是 | — | 执行者标识，由 SDK 提供 |
| `role` | `text` | 是 | — | 执行者或消息的角色信息 |
| `ordinal` | `bigint` | 否 | — | 旧库导入时的行顺序 |

**数据库约束**

- `PRIMARY KEY (scope, id)`

<a id="tbl-spark_legacy_messages"></a>

### 旧消息归档 · `mem0app.spark_legacy_messages`

**使用场景**　核对历史会话迁移结果。

**表的作用**　按旧库范围和原消息 ID 保存归档。不会作为请求日志输入或输出。

[建表语句](snapshots/gaussdb-schema.sql#L155) · 8 个字段

| 字段 | 数据类型 | 可空 | 默认值 | 字段含义 |
|---|---|:---:|---|---|
| `scope` | `text` | 否 | — | 迁移来源 SQLite 文件名去掉扩展名后的标识 |
| `id` | `text` | 否 | — | 消息 ID |
| `session_scope` | `text` | 是 | — | SDK 会话隔离键，同一范围内按序号取最近消息 |
| `role` | `text` | 是 | — | 发送方角色 |
| `content` | `text` | 是 | — | 消息文本 |
| `name` | `text` | 是 | — | 可选的发送方名称 |
| `created_at` | `text` | 是 | — | 消息创建时间文本 |
| `ordinal` | `bigint` | 否 | — | 旧库导入时的行顺序 |

**数据库约束**

- `PRIMARY KEY (scope, id)`

## 业务口径参考

[源表与导入](../docs/api/spark-source.md) · [增量同步](../docs/architecture/incremental-sync.md) · [调度策略](../docs/deployment/profile-scheduling.md) · [知识层级](../docs/architecture/knowledge-levels.md) · [控制台](../docs/development/dashboard.md) · [SQLite 迁移](../personainsight-api/src/personainsight/migrations/migrate_sqlite.py) · [向量存储](../personainsight-api/src/personainsight/providers/vector_store.py) · [请求采集](../personainsight-api/src/personainsight/api/request_payload.py)
