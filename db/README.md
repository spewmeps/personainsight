# PersonaInsight 首次建表

[init.sql](init.sql) 是首次安装的应用建表入口。它通过 gsql 的 `\ir` 按顺序读取 [init/](init/) 下的 SQL。复制到数据库服务器时，请保留整个目录结构。建表不会导入样本或创建控制台登录账号。

## 执行步骤

1. 按[安装指南](../docs/deployment/install.md)准备 openGauss 数据库。默认库名为 `mem0`，应用账号与模式同名，均为 `mem0app`。需要 DataVec、BM25 和 PL/pgSQL。可先执行 [GaussDB 兼容性检查](checks/gaussdb_8_218_check.sql)。
2. 本机启动脚本自动准备两张来源表。外部库启用 Spark 同步且没有来源表时，由 DBA 准备 `spark` 角色并单独执行 [spark.sql](spark.sql)。已有来源表请核对[字段及权限](../docs/api/spark-source.md)，该脚本会调整属主和触发器。
3. 选择以下一种方式创建应用表。首次安装入口要求当前应用模式为空。已有库使用[升级流程](../docs/deployment/install.md#旧库升级到版本-3)。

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
| [version.sql](init/version.sql) | 应用结构版本 |
| [schema.sql](init/schema.sql) | 站点原文、历史消息、同步状态、请求审计等 |
| [memory_compute_state.sql](init/memory_compute_state.sql) | 增量计算和到期索引 |
| [profile_schedule.sql](init/profile_schedule.sql) | 画像策略、调度队列、批次和执行记录 |
| [leases.sql](init/leases.sql) | 后台任务租约 |
| [admin.sql](init/admin.sql) | 管理员、API 密钥、令牌、请求日志和设置 |
| [vector.sql](init/vector.sql) | 当前模型的向量表和 BM25 索引，变量由入口提供 |

## 验收

```sql
SELECT max(version) FROM spark_persona_migrations;
SELECT schemaname, count(*) FROM pg_tables
WHERE schemaname IN (current_schema(), 'spark2012')
  AND left(tablename, 6) = 'spark_'
GROUP BY schemaname;
```

当前版本为 3。空库首次安装包含 30 张应用表，启用来源同步后另有 2 张来源表。新增嵌入模型或实体集合后表数可能增加。

[数据字典](gaussdb-dictionary.md)和[历史快照](snapshots/gaussdb-schema.sql)保留旧版归档表的说明，仅用于对照。请勿将快照用于首次安装。
