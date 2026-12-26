# PersonaInsight 控制台

从项目根目录运行 `make up`。控制台默认使用 http://127.0.0.1:28999 ，通过同源路径 `/mem0-api` 访问后端。模型、数据库及服务凭据只交给后端。前端依赖使用 pnpm-lock.yaml 锁定。

登录后打开「系统管理 → MCP 工具调试」。输入独立的 MCP 客户端令牌，获取授权工具，展开 JSON Schema 并填写参数。调试页通过共享的 HTTP 接口执行真实调用，令牌仅保存在页面内存中。请优先使用专用只读令牌。协议级调试请使用 [MCP 客户端](../example/clients/mcp_client.py)。

在 Linux 或 WSL2 的项目根目录执行以下命令。脚本安装锁定依赖，后台启动开发服务器，等 `/api/health` 就绪后返回。再次启动会复用当前端口已就绪的进程。

```bash
bash start_frontend.sh           # 仅后台启动前端
bash start_frontend.sh --with-api --debug  # 先检查或启动本地 Mem0 API，再启动或复用前端
bash start_frontend.sh --debug   # 后台启动并显示调试信息
bash start_frontend.sh --status  # 检查进程和健康状态
bash start_frontend.sh --logs    # 持续查看日志，Ctrl+C 仅退出日志查看
bash start_frontend.sh --stop    # 停止本脚本启动的后台前端
bash start_frontend.sh --foreground  # 前台调试，Ctrl+C 停止
```

默认日志为 `.runtime/frontend-28999.log`。自定义端口时，管理命令需使用相同的端口设置。脚本退出后服务继续运行，关闭 WSL 实例或重启系统后需要重新启动。推荐 Node.js 22，优先使用本机 pnpm 10，缺少时通过 npm 临时运行项目指定的 pnpm。仅启动前端无需 Python。`--with-api` 需要已配置的 Demo Python 环境和数据库，会检查并补建应用表，不注入样本。`--stop` 仅停止前端。调试时使用 `bash start_frontend.sh --debug`，查看工具版本、代理地址、安装过程和 Node.js 警告。

脚本只读取根目录 `.env` 的 `MEM0_DASHBOARD_PORT` 和 `MEM0_API_PORT`，同名环境变量优先。前后端均使用本机回环地址。访问 `/api/health` 检查前端，登录和数据查询需要另行启动后端。使用生产构建在本机启动控制台可运行 `./scripts/dev/run_dashboard.sh`。完整说明见[控制台手册](../docs/development/dashboard.md)。
