# Worker 首次扫描失败：SQLSTATE 22P02 排查手册

适用于执行 `bash start_worker.sh` 后，应用表和来源表检查通过，但画像调度器首次扫描退出，调用栈包含 `backlog.py:78 seed` 和 `backlog.py:41 source_query` 的情况。以下代码位置以版本 `a4e5ae4` 为准。

## SIT 复现结论与修复验证

本次 SIT 环境的 GaussDB 在聚合浏览时间时拒绝将文本 `1798441707` 直接转换为 `timestamptz`。它是有效的 Unix 秒级时间戳，对应北京时间 `2026-12-28 15:08:27`。登录时间换算成功，无需修改 `last_login_time` 或重建表。

修复后的 Worker 在首次扫描和增量扫描中直接把 10 位数字作为秒、13 位数字除以 1000 换算为秒。逐行加工时转为北京时间，并保留毫秒。原有日期时间字符串仍可用。若遇到无法解析的时间，扫描阶段可临时按当前时间安排检查；逐行加工仍会报告异常，不用当前时间替代真实行为时间。

先在仓库根目录执行 `bash example/check_worker_22p02.sh`，它使用当前 Worker 的时间表达式。需要查看异常样例时加 `--details`，分享前脱敏。下文 3.1 的原始强转 SQL 仅用于复现旧版错误，不是修复后的验收条件。

## 1. 确认故障阶段

```text
应用表检查完成，共 27 张，本次补建 0 张
启动画像调度器和执行器，正在首次扫描
Worker 启动或运行失败 · InvalidTextRepresentation · SQLSTATE=22P02 · 12049 · 请检查该步骤的输入和依赖 · backlog.py:78 seed ← backlog.py:41 source_query ← cursor.py:98 execute
Worker 已退出，退出码 1
```

**已确认：** 数据库连接成功。失败发生在 [seed 的首次入队 SQL](../../personainsight-api/src/personainsight/workers/backlog.py#L78)，不是模型调用。该 SQL 合并用户最近登录、浏览和 Agent 访问时间，排除已发布的用户，再将候选用户写入调度队列。

**尚未确认：** `22P02` 表示某个文本值无法按目标类型解析，不能仅凭错误码断定是时间字段。表检查通过也不代表所有行都能转换。[日志格式化逻辑](../../personainsight-api/src/personainsight/workers/diagnostics.py#L48)没有完整输出数据库错误正文，不能把 `12049` 直接当成用户 ID 或异常值。

## 2. 先核对环境和表结构

以下 SQL 均为只读查询。示例数据库为 `spark`，应用模式和来源模式均为 `spark2012_sit`。请使用与 Worker 相同的数据库账号、兼容模式和会话时区，按实际配置替换模式名。大表聚合可能全表扫描，建议低峰执行。各查询单独执行，记录首个失败语句、SQLSTATE 和脱敏后的数据库原始错误。

```sql
SELECT current_database(), current_user, current_schema();
SHOW TIME ZONE;

SELECT table_schema, table_name, column_name, data_type, character_maximum_length
FROM information_schema.columns
WHERE (table_schema = 'spark2012_sit' AND table_name IN (
           'spark_ai_assistant_user_portrait',
           'spark_ai_assistant_user_portrait_feed'
       ))
   OR (table_schema = 'spark2012_sit' AND table_name IN (
           'spark_persona_core_profile_user_activity',
           'spark_persona_core_sync_user_state',
           'spark_persona_core_schedule_queue'
       ))
ORDER BY table_schema, table_name, ordinal_position;
```

第一组表使用 `MEM0_SPARK_SCHEMA`，第二组表使用 `MEM0_DB_SCHEMA`。对照[来源表 DDL](../../db/external/spark.sql)、[同步状态表](../../db/core/03_sync.sql)、[画像表](../../db/core/05_profile.sql)和[调度表](../../db/core/06_schedule.sql)核查：

| 表 | 本次 SQL 涉及的重点字段 | 项目预期类型 |
| --- | --- | --- |
| 画像来源表 | uid、last_login_time、del_flag | bigint、varchar(255)、smallint |
| 行为来源表 | uid、type、del_flag、update_time | bigint、smallint、smallint、varchar(255) |
| 用户活跃表 | owner_id、accessed_at | text、double precision |
| 同步状态表 | owner_id、key、value | text |
| 调度队列表 | owner_id、user_id、batch_id、activity | text、text、text、double precision |

## 3. 拆分复现首次扫描

### 3.1 行为表：先测筛选条件，再测时间转换

```sql
SELECT count(*)
FROM spark2012_sit.spark_ai_assistant_user_portrait_feed
WHERE type = 1 AND coalesce(del_flag, 0) = 0;
```

若这里失败，先核对 `type`、`del_flag` 是否为字符列，以及是否存在无法与数字比较的值。若通过，再执行与源码相同的浏览时间聚合：

```sql
SELECT uid,
       max(extract(epoch FROM coalesce(update_time::timestamptz, current_timestamp))) AS viewed
FROM spark2012_sit.spark_ai_assistant_user_portrait_feed
WHERE type = 1 AND coalesce(del_flag, 0) = 0
GROUP BY uid;
```

若仅聚合失败，重点检查浏览记录的 `update_time`。以下查询不做时间强转，筛选空白、纯数字时间戳、字面量 `null` 等非标准格式：

```sql
SELECT id, uid, update_time
FROM spark2012_sit.spark_ai_assistant_user_portrait_feed
WHERE type = 1 AND coalesce(del_flag, 0) = 0
  AND update_time IS NOT NULL
  AND (trim(update_time::text) = ''
       OR trim(update_time::text) !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}')
LIMIT 30;
```

这只是格式初筛，不是日期校验。非法月份、无效时区等可能通过正则。若未找到异常，可给聚合查询追加 `AND id BETWEEN 下界 AND 上界`（放在 `GROUP BY` 之前），逐步缩小失败区间。不要仅用 `LIMIT` 判断全表转换成功。

### 3.2 画像表：复现登录时间计算

调度器按字符串格式区分 Unix 秒、毫秒和日期时间。以下查询用聚合触发计算，避免返回所有用户明细：

```sql
SELECT max(CASE
    WHEN trim(last_login_time::text) ~ '^[0-9]{10}$' THEN last_login_time::double precision
    WHEN trim(last_login_time::text) ~ '^[0-9]{13}$' THEN last_login_time::double precision / 1000.0
    WHEN trim(last_login_time::text) ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'
        THEN coalesce(extract(epoch from last_login_time::text::timestamptz), 0)
    ELSE 0
END) AS latest_login
FROM spark2012_sit.spark_ai_assistant_user_portrait
WHERE coalesce(del_flag, 0) = 0;
```

若失败，先单独验证 `del_flag` 条件。再筛选格式异常的值：

```sql
SELECT uid, last_login_time
FROM spark2012_sit.spark_ai_assistant_user_portrait
WHERE last_login_time IS NOT NULL
  AND (trim(last_login_time::text) = ''
       OR trim(last_login_time::text) !~ '^([0-9]{10}$|[0-9]{13}$|[0-9]{4}-[0-9]{2}-[0-9]{2})')
LIMIT 30;
```

初筛仅检查格式。日期前缀正确但日期无效时，上面的直接转换仍可能报错，Worker 会回退到安全解析并将无效登录时间按 0 处理。

### 3.3 两组查询都通过

不要据此认定源表一定无误。继续对照 [seed 完整 SQL 和绑定参数](../../personainsight-api/src/personainsight/workers/backlog.py#L80)，依次核查：

1. 两张来源表的 `uid` 能否直接关联，拼接得到的 `owner_id` 是否与应用表字段类型一致。
2. `accessed_at` 能否与浏览、登录时间共同参与 `greatest`，同步状态表的 `value` 是否允许与文本 `'null'` 比较。
3. 若只读查询正常，检查已有队列表的列类型、约束和触发器，以及驱动绑定的批次号、时间和布尔参数。请 DBA 按故障时间提取数据库原始报错，不要在业务库直接重放入队写操作。

## 4. 旧版本为什么没有自动降级

[source_query](../../personainsight-api/src/personainsight/workers/backlog.py#L36) 仅在收到 `22007`、`22008`、`22009` 或 `0A000` 时回滚到保存点，并用临时时间解析函数替换 `update_time::timestamptz` 后重试。此次 `22P02` 不在其中，因此异常直接向上抛出。

修复后，`22P02` 也会触发一次时间转换降级重试。它只替换日期解析分支，数字时间戳仍按原值计算。若错误来自整数、连接条件或队列字段，重试仍会报错，需要继续排查。

## 5. 修复与复核

- 数据格式异常：由来源方核实真实值，按[写入约定](../../docs/api/spark-source.md)修正并重新标记待同步。不要批量用当前时间覆盖历史记录。
- 实际表结构不一致：先确认部署版本和数据契约，由 DBA 评估迁移或适配方案。不要删表、清空队列或手动标记同步成功。
- 复跑失败的只读查询。通过后，在仓库根目录检查 Worker 状态，确认没有同租户调度实例持锁后再启动。启动会处理真实任务，可能写库并调用模型。

```bash
bash start_worker.sh --status
# 仅在确认没有运行中的调度实例后执行
bash start_worker.sh --debug
tail -n 100 .runtime/worker.log
```

验收以新日志中首次扫描完成、Worker 持续运行、控制台执行历史符合预期为准。持锁不代表所有用户都处理成功。若仍失败，请提供代码版本、数据库版本及兼容模式、相关字段类型、失败 SQL 和脱敏错误正文。不要提供密码、令牌或用户原文。
