# PersonaInsight 记忆服务部署与升级

项目自己的 [FastAPI 服务](../../personainsight-api/src/personainsight/api/application.py) 负责登录、密钥、记忆、历史、实体、模型配置和发布接口。进程内使用锁定版本的 `mem0ai==2.2.1` 和项目的 GaussDB 适配器。安装依赖后，启动无需访问 GitHub、下载 Server 源码或准备接口缓存。真实推理和向量计算仍需要可达的模型端点。保留 [SDK 许可证](../../licenses/LICENSE.mem0) 和 [控制台许可证](../../personainsight-console/LICENSE)。

## 选择运行方式

在项目根目录按[安装指南](install.md)准备 Python 依赖、数据库与模型配置。配置项见 [.env.example](../../.env.example)。使用外部数据库时先确认目标库、模式和权限。

| 用途 | 执行方式 |
|---|---|
| 本机 Demo、Worker | 默认留空 `MEM0_SERVER_URL`，直接调用 Python 服务层。Demo 01 无需前端和 API 进程。 |
| 控制台 | `bash start_frontend.sh --with-api --debug` 依次启动或复用 API 和前端。浏览器访问 http://127.0.0.1:28999 ，保留同源代理 `/mem0-api`。 |
| 只启动本地 Demo API | `bash example/run_demo.sh start-api --debug`。默认监听 127.0.0.1 的 28888 端口。 |
| 分机部署 | 客户端设置 `MEM0_SERVER_URL` 和与服务端一致的 `MEM0_SERVER_KEY`。远程失败会报错退出。使用整套启动脚本时设置 `MEM0_AUTO_API=0`。后端直接使用本机 SDK。 |
| MCP | Streamable HTTP 使用 `/mcp`，HTTP 工具使用 `/api/v1/tools`。可信本机进程设置 `SITE_USER`、`SITE_DATASET` 后运行 `python -m personainsight.mcp`。详见[工具清单](../api/tools.md)。 |

## 升级已有实例

1. 备份数据库、配置和服务密钥。安排停机窗口，停止旧版 API、前端和 Worker，避免启动脚本复用旧进程。由项目本机脚本启动的服务可用 `bash scripts/dev/stop_stack.sh` 停止。同步代码和依赖，容器环境按 [Compose 指南](compose.md) 重建镜像。
2. 保持原数据库、模式、租户、模型及向量维度。已有库无需重跑空库建表 SQL。保留账号、记忆、来源、历史、同步状态和已有请求审计表。新版本不再读写请求审计表，新库创建 27 张应用表，另有 2 张可选来源表。
3. 重启应用并重新登录一次。旧会话失效。新会话刷新时轮换令牌，退出使该会话失效，修改密码使账号现有会话全部失效。首次安装应在可信网络完成管理员注册，然后再开放访问。
4. 旧应用密钥须通过哈希校验且能关联创建者。使用 `X-API-Key` 时省略 `user_id` 或填写创建者的账号 UUID。业务用户编号与控制台账号 UUID 不通用。无法确认归属时在控制台轮换密钥。服务密钥只给受信任的发布器，远程客户端自动附带 `X-Site-Subject`，不得将服务密钥发给浏览器。
5. 内网机机调用可启用 `MCP_UID_ENABLED=1`，通过 `X-Persona-UID` 指定工号，MCP 只读，HTTP 工具可读写。令牌模式使用独立的 `MCP_CLIENTS` Bearer 令牌，HTTP 默认授予 11 个只读工具，4 个写工具需逐项授权。MCP 始终仅开放四个只读工具与授权范围的交集。保留 Host、Origin 与主体检查。HTTP 和 MCP 不记录请求报文或执行接口限流。同步历史、运行错误和汇总指标仍可用于排障。

## 验证

```bash
bash example/run_demo.sh check-db --debug
bash example/run_demo.sh start-api --debug
curl -fsS http://127.0.0.1:28888/health
curl -fsS http://127.0.0.1:28888/ready
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:28888/memories
```

两个探针应成功，未认证访问记忆接口应返回 401。检查本地启动日志可用 `tail -n 60 .runtime/mem0.log`。确认允许写入示例数据并调用模型后，运行 `bash example/run_demo.sh 01 --debug` 验证同步。若仍看到下载接口文件的提示，检查工作目录、Python 导入路径和正在运行的旧进程。

需要回滚时先停写，再恢复配套的旧版前后端、依赖和配置。旧版需要原接口缓存及审计表。全新安装的库不可直接交给旧版运行。恢复数据库备份前核对备份后的增量写入，避免丢失数据。
