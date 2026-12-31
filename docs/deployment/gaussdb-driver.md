# 连接 GaussDB

## 选择驱动

在项目根目录的 `.env` 中配置 `MEM0_DB_DSN` 和应用模式 `MEM0_DB_SCHEMA`。如果 psycopg2 已能连接目标实例，保留默认的 `MEM0_DB_DRIVER=psycopg2` 即可。SQLAlchemy 和直接连接共用这个选项。

需要华为 Python 驱动时，在应用使用的环境中安装 PyPI 包，并设置 `MEM0_DB_DRIVER=gaussdb`。项目测试使用 1.0.4，以下命令在安装项目基础依赖后执行。

```bash
python -m pip install gaussdb==1.0.4
# 使用项目 uv 虚拟环境时可改用
uv pip install --python .venv/bin/python gaussdb==1.0.4
```

两个命令任选一个。重新执行 `uv sync` 后可能需要重装可选包。应用直接导入环境中的 gaussdb。旧部署可移除 `MEM0_GAUSSDB_MODE`、`MEM0_GAUSSDB_DRIVER_DIR` 和 `PERSONA_GAUSSDB_TMPDIR`，不再需要驱动压缩包或本地 wheel。

## 从项目旧版离线包一键修复

在 Linux x86_64 上，已有项目 505.2.1.SPC1000 离线包时，保留 `MEM0_DB_DRIVER=gaussdb`、DSN、Schema 和以下两项配置。分布式实例将模式改为 `Distributed`。

```dotenv
MEM0_GAUSSDB_MODE=Centralized
MEM0_GAUSSDB_DRIVER_DIR=.runtime/gaussdb-check
```

将对应的 `Centralized.tar.gz` 或 `Distributed.tar.gz` 和 `gaussdb-1.0.4-py3-none-any.whl` 放在上述目录。在项目根目录运行以下命令。

```bash
bash example/check_gaussdb.sh --fix
```

脚本使用后端的解释器，按项目原校验值检查需要用到的离线文件，缺少 Python 包时在该环境离线安装。它在 `.runtime/` 中解压客户端并验证加载路径和连接参数解析。如果系统无法定位 libpq，脚本会从校验过的 wheel 创建专用副本，指定库的绝对路径。请保留生成的客户端目录。

本地检查通过后，脚本将原配置备份到 `.runtime/gaussdb.env.*`，更新 `.env` 中的 `MEM0_GAUSSDB_LIB_DIR`，然后检查认证、Schema 和 `SELECT 1`。即使连接失败也会保留已验证的本地配置。重复运行会复用可用的客户端。仅需检查时使用 `--connect`，不连接数据库时使用 `--load-only`。修复后通过项目启动脚本运行 API 和 Worker。

## 可选的 Linux 动态库目录

默认由系统查找 libpq。如果需要使用特定客户端库，在 `.env` 中设置下列变量，指向已解压、直接包含 `libpq.so.5` 和配套依赖的可信目录。相对路径按项目根目录解析。

```dotenv
MEM0_GAUSSDB_LIB_DIR=/opt/gaussdb/lib
```

选择 gaussdb 时，项目的示例、Worker 和 Conda 部署启动脚本会在启动 Python 前将该目录加入 `LD_LIBRARY_PATH` 首位。目录中的其他库也可能影响进程，请检查 OpenSSL 等依赖是否兼容。直接运行 Python 或自建服务时，请在进程启动前自行设置搜索路径，例如

```bash
LD_LIBRARY_PATH="/opt/gaussdb/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" python -m personainsight
```

## 验证

在项目根目录执行。独立检查脚本固定使用 gaussdb，优先选取 `PYTHON` 指定的解释器，其次使用项目 `.venv`，最后使用 PATH 中的 python。

```bash
# 只导入 gaussdb 并查看 libpq 版本。Linux 下还会检查实际加载路径。
bash scripts/database/gaussdb/check.sh --load-only
# 用 gaussdb 连接外部 DSN 并执行 SELECT version()
bash scripts/database/gaussdb/check.sh
# 使用应用当前选择的驱动，验证应用模式和 SELECT 1
bash example/run_demo.sh check-db --debug
```

使用默认 psycopg2 时只需最后一条命令。导入成功后仍需验证数据库认证。若连接成功但应用检查失败，请确认账号可访问 `MEM0_DB_SCHEMA`。排查认证问题时可向 DBA 提供时间、来源 IP 和 SQLSTATE，避免发送密码或完整 DSN。

## Docker Compose

设置外部 DSN 和 `MEM0_DB_DRIVER=gaussdb` 后运行 `./compose.sh up -d --build backend`。脚本自动加入 `docker/compose.gaussdb.yaml`，构建时安装 PyPI 驱动和系统 libpq。仅当设置了自定义库目录时，脚本才加入 `docker/compose.gaussdb-lib.yaml`，把目录只读挂载到 `/opt/gaussdb-lib`。请确保容器用户 UID 10001 有读取权限。直接使用 Docker Compose 时按需指定上述覆盖文件，并使用宿主机绝对路径。

更改配置后重启 API 和 Worker。切回 psycopg2 时取消自定义目录并重新创建容器。

## 向量表与关键词检索

如果 `check-db` 成功但创建向量表时报 `42704`，可执行 [8.218 能力检查](../../db/checks/gaussdb_8_218_check.sql)。在项目根目录执行 `bash example/run_demo.sh seed-demo --debug` 可自动检查应用表并导入测试数据。建表权限和模型维度须与目标环境相符。

- 新表优先采用 GaussDB 原生 [floatvector](https://support.huaweicloud.com/centralized-devg-v8-gaussdb/gaussdb-42-1666.html)，使用 `1 - cosine_distance(...)` 计算相似度。应用按 1 到 4096 维校验，建表时声明维度，写入和查询向量须与列维度一致。拒绝空值、非有限数和超出单精度范围的元素。仅在标量列上创建主键和范围索引，余弦查询采用精确检索。程序按实际列类型读写已有向量表，不删除或转换原有数据。
- 系统目录登记了 bm25 仍不能确认支持 DataVec 的文本打分操作符 `<&>`。因此 floatvector 路径默认不建 BM25 索引。应用按相同用户、时间和元数据条件读取候选文本，再在进程内计算 BM25。中文按单字和相邻双字切分，英文按小写词切分。排序与数据库分词可能有差异，大规模数据请先评估延迟和内存。
- openGauss DataVec 仍使用 `vector`、`<=>` 和原生 BM25。静态 SQL 文件（含 Navicat 版）面向 DataVec，只有应用建表流程会自动选择类型。
