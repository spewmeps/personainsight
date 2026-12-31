# 2012 网站原始数据同步

本机 openGauss Lite 8.0.0-RC1 使用数据库 `mem0`。源表位于 `spark`，所有者为不可登录角色 `spark`。站点数据和同步日志仍在 `mem0app`。适配器使用同一数据库事务，未连接外部生产库。

## 本机测试库导入示例

仅在隔离测试库执行。请先按[安装指南](../deployment/install.md)安装依赖，确认 `MEM0_DB_DSN` 为空。以下命令会向当前连接的库写入样本并启动宿主机服务。使用 Compose 时将最后一行换成 `make up`，已有业务来源表时跳过样本导入。

```bash
./scripts/database/run_opengauss.sh
.venv/bin/python -m personainsight.migrations.migrate_spark
./scripts/dev/run_stack.sh
```

建表脚本见 [spark.sql](../../db/external/spark.sql)。导入器一次事务读取 `example/datasets/user_data/*.json`，跳过已有 uid，包含已删除用户。迁移中断时事务回滚。原文件保留供演示和恢复，后续修改以源表为准。未提供的 w3id 和姓名用空字符串，未提供的登录时间留空。负数行为 ID 留给样本，业务写入建议使用正数。主键已包含 uid 索引。

## 写入约定

本节描述当前 Worker 支持的格式。[源表写入方案二](spark-source-contract.md)列出了拟新增的字段和验收要求，完成兼容性验证后再切换上游。

画像表的 `last_login_time` 为可空的 `varchar(255)`，初始化调度将空值及无法解析的登录时间视为无登录记录。该字段与两张表的 `update_time` 均支持 ISO 8601 日期时间、10 位 Unix 秒级时间戳字符串和 13 位 Unix 毫秒级时间戳字符串。例如 `1798441707`、`1798441707000` 与 `2026-12-28T15:08:27+08:00` 表示同一时刻。建议优先写带时区的日期时间，或使用统一单位的时间戳。

- `spark_ai_assistant_user_portrait` 每人一行，`portrait_data` 是完整快照。支持字符串数组、所在部门字符串，以及带 record_id、occurred_at 的结构化记录数组。替换时移除的条目会撤回。缺少发生时间时按 update_time 处理，无时区按北京时间解释。建议保留每条真实事件的时间和稳定编号。
- `spark_ai_assistant_user_portrait_feed` 每个行为一行，id 和 uid 不变。按业务 DDL 写入 type、uni_entity_id、entity_context 即可。本机额外保留可空的 source_id 用于迁移原编号，Worker 也支持无此列的表。行为时间取 update_time。文章传标题、原文 URL、已有摘要、作者、文章所属栏目和技术要素，不传正文。新表的 `entity_context` 为 text。存量限长表可在维护窗口执行[扩容脚本](../../db/external/migrate_entity_context.sql)，已丢失的内容需从上游重新同步。
- `portrait_data` 使用 `{"订阅品牌/技术方向":["PyTorch","模型推理"]}`，兼容旧键 `订阅品牌`。订阅表示对相应方向的持续关注，直到退订或从快照移除。
- 旧表如仍限制 type 为 1～11，写入报名前请执行[报名类型迁移](../../db/external/migrate_registration.sql)。脚本使用原建表脚本的默认约束名。
- 默认 is_flash=0。本机业务列更新触发器自动置 0，未指定新时间时更新 update_time。外部表如未安装触发器，写入方须同时置 0 并维护 update_time。请使用 del_flag=1 软删除，物理 DELETE 无法触发轮询。用户软删除撤回该用户的扩展数据，不删除源表行。恢复用户会重新读取未删除的行为。
- 画像分类中原有的两种评论均映射为类型 2。AI 提问只同步授权的用户消息。没有方案、摘要、获奖结果或职位时不推断。

文章上下文支持多行文本和 JSON 对象。原文 URL 仅用于溯源和去重。以下为多行格式示例。

```text
文章标题：推理服务优化实践
原文 URL：https://example.com/article/42
摘要：结合实测数据分析推测解码的适用条件。
作者：示例作者
文章所属栏目：工程实践
技术要素：推测解码、推理优化
```

任职及成果类行为也可传结构化 JSON。例如根技术使用 `root`、`role`，技术货架使用 `shelf`、`asset`、`maintainer`，创新先锋使用 `subject`、`contribution`、`outcome`。仅有自由文本时保留原文，缺少任职或成果字段时不能据此认定专家。

| type | entity_context 建议格式，字段用全角竖线分隔 |
| --- | --- |
| 1 浏览 | 标题｜摘要 |
| 2 评论 | 标题｜评论 |
| 3 收藏、4 点赞、6 分享 | 标题 |
| 5 发布 | 标题，补齐后写标题｜摘要 |
| 7 火花奖 | 项目｜难题｜方案｜实际进展 |
| 8 难题揭榜 | 难题｜方案，多项建议分行分配不同 id |
| 9 根技术 | 技术名称｜说明｜职位 |
| 10 技术货架 | 货架名称｜说明｜职位 |
| 11 创新先锋 | 项目及贡献描述 |
| 12 报名 | 活动名称或 `{"activity":"推理研讨会"}`。单次报名即可表示对该活动感兴趣，按 30 天处理，不代表出席或长期关注 |

```sql
INSERT INTO spark.spark_ai_assistant_user_portrait
(uid,w3id,name,portrait_data) VALUES
(900001,'test900001','示例用户','{"关注的学术领域":["深度学习"],"所在部门":"示例部门"}');
INSERT INTO spark.spark_ai_assistant_user_portrait_feed
(id,uid,type,uni_entity_id,entity_context) VALUES
(90000101,900001,5,'A001','训练优化');
UPDATE spark.spark_ai_assistant_user_portrait_feed
SET entity_context='训练优化｜介绍显存占用分析方法', is_flash=0 WHERE id=90000101;
UPDATE spark.spark_ai_assistant_user_portrait_feed
SET del_flag=1, is_flash=0 WHERE id=90000101;
```

## 发布与核查

统一 Worker 启动即扫描，以后每 600 秒发现待处理 uid。默认仅租户 demo 的 extended 接入，其他租户需显式配置 MEM0_SOURCE_TENANT 与 MEM0_TENANT 一致。内部待办轮询仍为 3 秒。首次或缺少行为映射时读取用户快照。后续只读取待处理行为，画像行有变化时单独比较完整画像 JSON。使用 `spark_persona_core_sync_user_state` 的 `spark_feed_keys` 映射识别旧记录，未出现在增量中的其他行为保持不变。详见[增量设计](../design/memory-extension-design.md)。不同用户共用现有并发和模型限流。删除优先。实际完成时间还取决于排队和模型耗时。

同一用户的源数据转换失败会保留待同步状态，修正后下轮重试。发布失败按原队列重试，重试耗尽后下一轮源表扫描可重新调度。核验 Mem0 成功后，发布、变更日志确认和 is_flash=1 在同一事务提交。通过 openGauss 行版本 xmin 校验，期间再修改的行保留 0。该标记表示该版已按权限、撤回与时效规则处理，不能直接等同于向量数量。若改为跨库部署，需要另行设计跨库确认。

```sql
SELECT uid,is_flash,del_flag,update_time FROM spark.spark_ai_assistant_user_portrait;
SELECT uid,type,is_flash,count(*) FROM spark.spark_ai_assistant_user_portrait_feed
GROUP BY uid,type,is_flash ORDER BY uid,type,is_flash;
```

用 `.venv/bin/python -m tests.integration.test_spark` 在隔离表和独立租户验证失败、并发更新、补摘要及删除。运行日志在 `.runtime/worker.log`。
