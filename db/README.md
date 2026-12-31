# PersonaInsight 首次建表

## 自定义模式与账号

仓库内 SQL 使用默认名称。自定义部署时，在根目录 `.env` 填写应用表属主 `MEM0_DB_USER`、应用模式 `MEM0_DB_SCHEMA` 和来源模式 `MEM0_SPARK_SCHEMA`，保留独立的来源表属主角色 `spark`。在已安装后端的 Python 环境中执行以下命令，按需选择完整安装或仅来源表。请先连接正确的数据库，脚本不会创建数据库或迁移旧模式。

```bash
mkdir -p .runtime
python scripts/database/build_init_sql.py --configured > .runtime/init_all.sql
python scripts/database/build_init_sql.py --source > .runtime/spark.sql
```

## 升级已有画像来源表

若行为表 `entity_context` 仍限制为 255 字符，完整摘要和结构化导入需要先执行 [migrate_entity_context.sql](external/migrate_entity_context.sql)。该脚本在事务内独占锁表并恢复 `feed_changed`，请安排维护窗口。自定义来源模式需替换脚本中的 `spark.`。

若 `last_login_time` 仍为 `bigint`，由 DBA 在维护窗口单独执行 [migrate_last_login_time.sql](external/migrate_last_login_time.sql)。自定义来源模式需先将脚本中的 `spark.` 替换为实际模式名。脚本会独占锁表，将原时间戳按十进制文本保存为 `varchar(255)`，保留 NULL，并恢复原有的 `portrait_changed` 触发器。已改为 `varchar(255)` 的库无需执行。首次建表脚本不会升级已有表。

## MCP 调用监控升级

已有 v5 库运行 `bash scripts/database/update_mcp_monitor.sh`，再加 `--check` 校验。脚本复用 [08_mcp.sql](core/08_mcp.sql)，仅补建监控表和索引。详见[部署与验证](../docs/deployment/mcp-monitor.md)。

## 记忆检索统计

API 启动时会为已有的版本 5 应用库补建 `spark_persona_core_memory_retrieval_daily`。该表按租户和北京时间自然日累计成功的站内检索次数，包含精确查询和语义检索，空结果也计一次。上线前的历史次数无法回填。

## 一份 SQL 创建全部 33 张表

只需复制 [init_all.sql](init_all.sql)。在目标 openGauss 数据库中用有建模式、转移属主和授权权限的 DBA 账号整份执行。数据库及 `mem0app`、`spark` 角色需预先存在，脚本不创建账号或设置密码。需要 DataVec、BM25 和 PL/pgSQL，默认模型为 `text-embedding-v4`，向量维度为 1024。

```bash
gsql -h db.example.internal -p 15432 -U db_admin -d mem0 -v ON_ERROR_STOP=1 -f db/init_all.sql
```

也可用支持 openGauss 和 PL/pgSQL 的客户端执行完整脚本。脚本在一个事务中创建 `mem0app` 下的 27 张核心表和 2 张控制台表，以及 `spark` 下的 2 张外部来源表。两张来源表都存在时跳过整个来源模块，保留原数据、权限、注释和触发器。仅存在一张时回滚并提示检查。应用模式已有表时拒绝执行。

维护模块 SQL 后，在项目根目录运行 `python3 scripts/database/build_init_sql.py` 更新合集和 Navicat 向量表脚本。执行合集不需要 Python 或其他 SQL 文件。

## 在 Navicat 中单独执行第 09 步

如果 01 至 08 已成功执行，且使用默认模型 `text-embedding-v4` 和 1024 维向量，请用同一应用账号连接原数据库，执行 `SELECT current_schema();` 确认当前模式与前面一致（默认 `mem0app`）。在「运行 SQL 文件」中选择 [09_vector_navicat.sql](09_vector_navicat.sql)，整份执行。脚本在一个事务中创建向量表和两个索引，需要 DataVec 和 BM25。

`core/09_vector.sql` 依赖 gsql 变量，直接在 Navicat 执行会在 `:collection` 处报错。已有应用表时请勿重跑首次安装合集。自定义模型或维度请参照下方的自定义模型说明。

## 仅创建应用表

[init.sql](init.sql) 是首次安装的应用建表入口。它通过 gsql 的 `\ir` 按顺序读取 [core/](core/) 和 [console/](console/) 下的 SQL。复制到数据库服务器时，请保留整个目录结构。建表不会导入样本或创建控制台登录账号。

### 执行步骤

1. 按[安装指南](../docs/deployment/install.md)准备 openGauss 数据库。默认库名为 `mem0`，应用账号与模式同名，均为 `mem0app`。需要 DataVec、BM25 和 PL/pgSQL。可先执行 [GaussDB 兼容性检查](checks/gaussdb_8_218_check.sql)。
2. 本机启动脚本自动准备两张来源表。外部库启用 Spark 同步且没有来源表时，由 DBA 准备 `spark` 角色并单独执行 [spark.sql](external/spark.sql)。已有来源表请核对[字段及权限](../docs/api/spark-source.md)，该脚本会调整属主和触发器。
3. 选择以下一种方式创建应用表。首次安装入口要求当前应用模式为空。已有库使用[升级流程](../docs/deployment/install.md#旧库升级到版本-5)。

### Compose 和自定义模型

在仓库根目录配置 `.env`，按安装指南安装依赖、构建镜像。运行 `make up` 会自动初始化。若要在启动服务之前单独建表，先运行 `make init-db`。两者均按 `EMBEDDING_MODEL` 和 `VECTOR_DIMENSION` 确定向量表名和维度，无需填写 SQL 参数。

### DBA 手工执行

[init.sql](init.sql) 默认对应 `text-embedding-v4` 和 1024 维。更换模型或维度时优先使用上面的配置方式。以下命令在仓库根目录执行，替换实际主机和端口，密码按提示输入。

```bash
gsql -h db.example.internal -p 15432 -U mem0app -d mem0 -c 'SELECT current_database(), current_user, current_schema();'
gsql -h db.example.internal -p 15432 -U mem0app -d mem0 -v ON_ERROR_STOP=1 -f db/init.sql
```

确认第一条命令返回预期的库、账号和应用模式后再执行第二条。入口使用 gsql 元命令，不能直接粘贴到通用 SQL 编辑器中运行。建表在一个事务中完成，失败时排查错误后重试。

## 建表顺序

| 文件 | 对象 |
|---|---|
| [core/01_system.sql](core/01_system.sql) | 结构版本和系统配置 |
| [console/01_auth.sql](console/01_auth.sql) | 控制台登录账号、刷新令牌 |
| [core/02_source.sql](core/02_source.sql) | 来源记录、修订号和变更流水 |
| [core/03_sync.sql](core/03_sync.sql) | 同步任务、待处理用户、发布进度和审计 |
| [core/04_memory.sql](core/04_memory.sql) | 记忆历史、短期消息、证据和删除补偿 |
| [core/05_profile.sql](core/05_profile.sql) | 增量计算和用户活跃信号 |
| [core/06_schedule.sql](core/06_schedule.sql) | 调度策略、队列、执行记录、批次、模型调用和租约 |
| [core/07_auth.sql](core/07_auth.sql) | API 密钥，签发人关联控制台账号 |
| [core/09_vector.sql](core/09_vector.sql) | 当前模型的向量表和 BM25 索引 |

## 索引与查询

- 任务历史按租户、状态和执行编号翻页。定时任务统计只索引用户 ID 为空的记录，按时完成率只索引已成功且有结束时间的有效优先级记录。
- 调度队列支持按租户和用户、租户和截止时间筛选。待同步列表按优先级、变更时间排序。
- 未确认来源变更使用部分索引。变更和同步审计各有时间索引，支持控制台跨用户统计。
- API 密钥按前缀查找。使用 `EXPLAIN` 检查真实查询，少量记录时优化器可能选择顺序扫描。

## 验收

```sql
SELECT max(version) FROM spark_persona_core_schema_version;
SELECT schemaname, count(*) FROM pg_tables
WHERE schemaname IN (current_schema(), 'spark')
  AND left(tablename, 6) = 'spark_'
GROUP BY schemaname;
```

当前版本为 5。空库首次安装包含 27 张核心表和 2 张控制台表，启用来源同步后另有 2 张来源表。新增嵌入模型或实体集合后表数可能增加。

[数据字典](gaussdb-dictionary.md)和[历史快照](snapshots/gaussdb-schema.sql)保留旧版归档表的说明，仅用于对照。请勿将快照用于首次安装。
