# 在 Ubuntu 上验证 GaussDB 8.x Python 驱动

当 `bash run_demo.sh check-db --debug` 报“数据库 SASL 认证协商失败”时，可以用华为的 libpq 和 Python 适配器做一次独立连接测试。测试只执行 `SELECT 1`。脚本在临时目录加载驱动，退出时清理，不替换项目的 psycopg2，也不修改数据库配置。

适用环境为 WSL2 或 Linux、Ubuntu 22.04、x86_64、glibc 2.35、Python 3.12.16。在 Navicat 执行 `SELECT version();`，内核 `505.2.1.SPC0800` 对应 [GaussDB V2.0-8.218.0](https://support.huaweicloud.com/productdesc-gaussdb/gaussdb_01_012.html)。下文使用 8.x 发布包中的 `505.2.1.SPC1000`。华为未提供 Ubuntu 专用目录，这里选用 EulerOS 2.10 x86_64 的 libpq。两种部署模式的库都已在 Ubuntu 22.04 上通过加载测试，目标实例的认证结果以第 4 步为准。

## 1. 准备环境

下面的命令在同一个 Bash 终端执行。按实际情况替换 Conda 环境名和项目路径。

```bash
conda activate personinsight
cd /opt/src/personainsight
python -V
uname -m
ldd --version | head -1
python -I -c 'import dotenv, typing_extensions'
D="$PWD/.runtime/gaussdb-check"
mkdir -p "$D"
```

如果导入失败，在当前环境中运行 `python -m pip install python-dotenv typing-extensions`。下载及解包使用 curl、unzip、tar 和 sha256sum。

## 2. 获取驱动并校验（任选一种方式）

### A. 已有约 11 MB 的测试工具包

将随指南提供的 `GaussDB-8x-x86_64-check.zip` 放在项目根目录。它是从官方包提取后配上测试脚本的精简包。华为官网提供的是下方的完整包。没有精简包时直接使用方式 B。

```bash
echo 'f584b51dff9c4d05a777b165b7de457a46c3a21545c842bb216d332c0347ee9e  GaussDB-8x-x86_64-check.zip' | sha256sum -c - &&
  unzip -o GaussDB-8x-x86_64-check.zip -d "$D"
```

### B. 从官方来源下载

- [华为云驱动下载页](https://support.huaweicloud.com/helppanel-gaussdb/gaussdb_help_01_0009.html)中选择 **V2.0-8.x**。[完整驱动 ZIP（约 876 MiB）](https://dbs-download.obs.cn-north-1.myhuaweicloud.com/GaussDB/1772024234272/GaussDB_driver.zip) 和 [对应 SHA256 文件](https://dbs-download.obs.cn-north-1.myhuaweicloud.com/GaussDB/1772024234272/GaussDB_driver.zip.sha256) 需配套下载。
- Python 适配器使用 [PyPI 上的 gaussdb 1.0.4](https://pypi.org/project/gaussdb/1.0.4/)。它依赖 [GaussDB 客户端 libpq](https://github.com/huaweicloud-samples/database-gaussdb-python)。完整包内的旧版 Python wheel 不适用于本流程。

以下命令先校验完整 ZIP，再提取两种部署模式的原始客户端压缩包。只下载 Python 包，不安装到当前环境。

```bash
(
  set -eu
  cp scripts/database/gaussdb/{check.sh,SHA256SUMS} "$D/"
  cd "$D"
  url=https://dbs-download.obs.cn-north-1.myhuaweicloud.com/GaussDB/1772024234272/GaussDB_driver.zip
  curl -fL --retry 3 -o GaussDB_driver.zip "$url"
  curl -fL --retry 3 -o GaussDB_driver.zip.sha256 "$url.sha256"
  sha256sum -c GaussDB_driver.zip.sha256
  for mode in Centralized Distributed; do
    entry="GaussDB_driver/$mode/Euler2.10_X86_64/GaussDB-Kernel_505.2.1.SPC1000_Euler_64bit_Libpq.tar.gz"
    unzip -p GaussDB_driver.zip "$entry" > "$mode.tar.gz"
  done
  python -m pip download --no-deps --only-binary=:all: gaussdb==1.0.4
)
```

两种方式都要执行以下校验。应看到三个文件均为 `OK`。如果下载失败、找不到文件或哈希不一致，停止执行，检查下载版本及文件完整性。不要绕过校验或用本地计算值覆盖清单。

```bash
(cd "$D" && sha256sum -c SHA256SUMS)
```

## 3. 验证本地加载

从项目根目录同步最新版脚本。使用旧精简包或执行过 `git pull` 后也要做这一步，因为运行目录中的脚本不会随仓库更新。新版脚本在测试进程中按绝对路径加载华为配套的 libcrypto、libssl 和 libpq，避免 Conda 的 OpenSSL 引发 `OPENSSL_3.0.7 not found` 错误。

```bash
cp scripts/database/gaussdb/check.sh "$D/check.sh"
```

根据实例控制台显示的部署模式或 DBA 确认的结果选择一个值。集中式用 `Centralized`，分布式用 `Distributed`。仅凭内核版本无法区分两者。

```bash
mode=Centralized   # 分布式改为 mode=Distributed
bash "$D/check.sh" "$mode" --load-only
```

预期输出如下。此步骤不连接数据库，脚本会检查实际加载的 libpq 路径。

```text
Python 3.12.16 gaussdb 1.0.4 华为 libpq 加载成功
```

## 4. 验证认证和查询

保持在项目根目录。脚本优先使用当前终端非空的 `MEM0_DB_DSN`，其次读取项目根目录的 `.env`。如需明确使用文件配置，先执行 `unset MEM0_DB_DSN`。核对地址、端口、账号及 SSL 参数与 Navicat 一致。以下仅为配置示例，请勿覆盖已有有效配置或提交密码。

```dotenv
MEM0_DB_DSN="host=db.example.com port=8000 dbname=spark user=spark password=REPLACE_ME"
```

```bash
bash "$D/check.sh" "$mode"
```

成功时最后一行应为 `数据库认证和 SELECT 1 均成功`，退出码为 0。该结果只验证独立驱动的连接和查询能力，未验证应用表权限、向量索引或完整业务流程。

## 5. 让 Demo、API 和 Worker 使用华为驱动

项目根目录的 [`.env.example`](../../.env.example) 已提供以下配置模板。默认使用 psycopg2，华为驱动示例保留为注释。分布式使用 `Distributed`，集中式使用 `Centralized`。

```dotenv
# MEM0_DB_DRIVER=gaussdb
# MEM0_GAUSSDB_MODE=Centralized
# MEM0_GAUSSDB_DRIVER_DIR=.runtime/gaussdb-check
```

程序读取进程环境变量和本地 `.env`，不会自动读取模板。集中式 8.218.0 使用下方示例。先核对 `check-db --debug` 中的主机、端口、数据库和目标实例。地址不同时先确认代理或映射关系，再运行会写入数据的命令。若只想在当前终端启用华为驱动，可执行以下命令。

```bash
export MEM0_DB_DRIVER=gaussdb
export MEM0_GAUSSDB_MODE=Centralized
export MEM0_GAUSSDB_DRIVER_DIR=.runtime/gaussdb-check
```

在根目录重新运行项目自带的连接检查。终端导出的同名变量优先于 `.env`。

```bash
bash example/run_demo.sh check-db --debug
```

确认调试输出包含 `gaussdb=1.0.4`、`华为 libpq`、所选模式和 `数据库连接、认证和 SELECT 1 均成功`。如果看到 `psycopg2=`，检查当前进程的 `MEM0_DB_DRIVER` 以及项目根目录。该命令不会创建表或写入用户数据。请确认当前模式下已完成应用表初始化、后端和模型配置已就绪，再执行 `bash example/run_demo.sh 01 --debug`。场景命令可能写入示例数据并调用模型。

驱动目录可以使用绝对路径或相对项目根目录的路径。应用只需要所选模式的 tar.gz 以及 gaussdb 1.0.4 wheel。首次加载时校验固定哈希，在进程私有临时目录解包，将适配器临时副本中的 libpq 查找路径指向华为库，并检查实际加载的库。原始 wheel、系统库和 Conda 安装均保持原样。文件缺失或校验失败会停止连接。宿主机需提供 libkeyutils.so.1 和 libstdc++.so.6。若临时目录禁止加载动态库，可将 `PERSONA_GAUSSDB_TMPDIR` 指向当前用户有权限使用且允许加载动态库的专用目录。

参考[华为 GaussDB 8.x 集中式 Psycopg 包指南](https://support.huaweicloud.com/centralized-devg-v8-gaussdb/gaussdb-42-0176.html)。该指南介绍厂商随包提供的 psycopg2 和动态库。本项目在 Python 3.12/3.13 下使用前述 gaussdb 适配器，不需要复制 psycopg2 到 site-packages 或全局设置 LD_LIBRARY_PATH。

### 向量表与关键词检索

如果 `check-db` 成功但创建向量表时报 `42704`，可执行 [8.218 能力检查](../../db/checks/gaussdb_8_218_check.sql)。在项目根目录执行 `bash example/run_demo.sh seed-demo --debug` 可自动检查应用表并导入测试数据。建表权限和模型维度须与目标环境相符。

- 新表优先采用 GaussDB 原生 [floatvector](https://support.huaweicloud.com/centralized-devg-v8-gaussdb/gaussdb-42-1666.html)，使用 `1 - cosine_distance(...)` 计算相似度。应用按 1 到 4096 维校验，建表时声明维度，写入和查询向量须与列维度一致。拒绝空值、非有限数和超出单精度范围的元素。仅在标量列上创建主键和范围索引，余弦查询采用精确检索。程序按实际列类型读写已有向量表，不删除或转换原有数据。
- 系统目录登记了 bm25 仍不能确认支持 DataVec 的文本打分操作符 `<&>`。因此 floatvector 路径默认不建 BM25 索引。应用按相同用户、时间和元数据条件读取候选文本，再在进程内计算 BM25。中文按单字和相邻双字切分，英文按小写词切分。排序与数据库分词可能有差异，大规模数据请先评估延迟和内存。
- openGauss DataVec 仍使用 `vector`、`<=>` 和原生 BM25。静态 SQL 文件（含 Navicat 版）面向 DataVec，只有应用建表流程会自动选择类型。

### 重启及回退

- 直接运行的 API 和 Worker 需要重启。相同配置也适用于 CLI 启动的子进程。
- Docker 用户更新镜像后运行 `./compose.sh up -d --build backend`。配置外部 DSN 和 gaussdb 后，启动脚本自动加载 `docker/compose.gaussdb.yaml`，只读挂载驱动目录。确保容器用户 UID 10001 可读取两个文件。直接使用 Docker Compose 时额外指定 `-f docker/compose.gaussdb.yaml`，自定义宿主机目录时设置绝对路径 `PERSONA_GAUSSDB_HOST_DIR`。
- 回退时把 `MEM0_DB_DRIVER` 改为默认的 `psycopg2` 并重启服务。默认路径无需华为驱动包。

## 6. 如何判断失败原因

| 现象 | 下一步 |
|---|---|
| 校验失败或找不到文件 | 核对上面的版本、文件名和下载来源。重新打开终端后需重新设置 `D` 和 `mode`。 |
| 提示缺少共享库或未加载包内 libpq | 核对 `uname -m`、glibc 版本和 Conda 环境。不要覆盖系统 libpq 或全局修改库搜索路径。 |
| 加载成功但认证失败 | 请 DBA 按测试时间、客户端来源 IP、数据库和账号核对接入规则及服务端日志。记录 SQLSTATE，不要发送密码或完整 DSN。参数 `password_encryption_type=2` 说明密码存储策略，无法单独证明本次连接使用的认证协议。 |
| 独立测试成功，原来的 check-db 仍报 SASL | 对照两次测试的连接配置。按第 5 步选择驱动并检查调试输出。无须为了该测试卸载原驱动或降低数据库认证强度。 |
