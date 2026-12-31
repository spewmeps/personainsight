# DeepSeek 个性化阅读推荐用例

在 `example/` 目录、已安装 demo 依赖的 Python 环境中执行。单例和批量都调用 [同一个 Agent](../../question_recommend_agent.py)，模型配置沿用项目根目录的 `.env`。运行时只加载模拟画像，无需启动 MCP、数据库或 Worker。

## 运行

```bash
# 查看目录、检查输入，不调用模型
python run_recommend_cases.py --list
python run_recommend_cases.py H01 --dry-run

# 执行单例或多个指定用例
python run_recommend_cases.py H01
python run_recommend_cases.py D03 D05

# 按场景或用户批量执行，可组合筛选
python run_recommend_cases.py --scene column
python run_recommend_cases.py --user U01
python run_recommend_cases.py --scene detail --user U03

# 执行全部，自动生成带时间戳的 Markdown 报告
python run_recommend_cases.py --all

# 一份报告对照两组，或者分开运行并保存
python run_recommend_cases.py --all --output result.md
python run_recommend_cases.py --all --profile-mode with --output profile-with.md
python run_recommend_cases.py --all --profile-mode without --output profile-without.md
python run_recommend_cases.py --scene column --profile-mode without

# 指定 Markdown 报告或 JSON 文件
python run_recommend_cases.py D03 D05 --output ../.runtime/详情页对比.md
python run_recommend_cases.py --all --output ../.runtime/deepseek-results.json
```

不带参数仅列出用例。每例先请求模型一次，未通过校验的条目最多再由模型重写两轮，目标为 5 条推荐。全量执行共 30 个用例，目标为 150 条推荐。分组执行与全量执行是两种选择，连续运行会重新请求模型。模拟画像正文及文章信息会传给配置的模型。用 `--dry-run --all` 可先离线检查整批输入。

## 用例清单

| 场景 | 有画像（18 例） | 无画像（12 例） |
| --- | --- | --- |
| 首页 | H01～H05、H06 | H00 |
| 栏目 | C01～C06 | C01-N～C06-N |
| 文章详情 | D01～D05、D06-P | D01-N～D04-N、D06 |

H01～H05 共用无画像对照 H00。D03 和 D05 共用 D03-N。H06 没有文章，关闭画像会使输入为空，保留为仅画像边界用例。无画像组关闭画像读取，不调用 MCP，也不传递任何模拟画像正文。

配置 `compare_to` 后，用例继承前一条指定用例的场景、栏目名、文章顺序与条数，单独指定相反的画像状态。例：`python run_recommend_cases.py C02 C02-N --output comparison.md`。参考文章和检查要点独立配置，不会送入模型。

同一行固定用户，横向比较场景变化。同一列比较不同角色的阅读需求。首页 H01～H05 使用完全相同的十篇文章，详情页只输入当前文章。

栏目用例用 `column_name` 指定栏目。检查第一条推荐是否以输入文章为参考，并请求检索本周的新案例。详情页建议依次检查文章总结、个性化精读、作者其他文章、相似阅读和技术进展。推荐语含缩写书名以 20～40 字为目标。报告按下发问题中《》内的完整标题统计文章引用。

| 模拟用户 | 首页 | 栏目 | 详情页 |
| --- | --- | --- | --- |
| U01 张伟 · 架构师 | H01 架构与尾延迟 | C01 推理服务架构 | D01 A02 四阶段分离 |
| U02 李明 · 推理工程师 | H02 引擎选型 | C02 性能评测 | D02 A08 多硬件实测 |
| U03 王磊 · 算子专家 | H03 算子与访存 | C03 MoE 与内存 | D03 A10 昇腾算子 |
| U04 陈晨 · Agent 开发 | H04 成本与成功率 | C04 Agent 工程 | D04 A01 推理强度 |
| U05 刘洋 · 技术规划 | H05 国产算力路线 | C05 异构算力 | D05 A10 生产就绪度 |
| 边界条件 | H06 仅画像，无文章 | C06 全部缺少部门信息 | D06 有文章，无画像 |

优先比较 D03 和 D05。两例均只输入 A10。检查王磊的推荐是否关注权重搬运与算子适配，刘洋的推荐是否关注部署缺口与验证路线。A10 基于源码分析，提问时应避免把分析当作硬件实测结论。

## 修改数据

[运行器](../../run_recommend_cases.py) 每次执行时重新读取以下三个文件。可复制整个目录后通过 `--data-dir 新目录` 切换数据集。

- [articles.json](articles.json) 中 A01～A10 对应所提供材料的原序号，保留标题、URL、摘要、作者、部门和技术要素。摘要和链接来自所提供的测试材料，未独立验证。未明确披露部门的条目留空。A06 的属性表与摘要引用链接不一致，采用属性表中的链接。
- [profiles.json](profiles.json) 中 U01～U05 采用材料后半部分的完整模拟画像，分别包括身份与能力、兴趣与关注、当前工作与目标、个人偏好。姓名仅作报告标识。虚拟岗位和组织关系不代表现实任职信息。
- [cases.json](cases.json) 中每项定义一次运行。复制一项并修改唯一编号即可新增用例。`articles` 使用 `"*"` 表示全部文章，数组表示按顺序选取，空数组表示仅画像。每个有画像用例绑定一个固定用户编号，方便重复对照。无画像用 `"profile": null`。首页每个用例最多生成 10 条。详情页必须且只能指定一篇文章。

```json
{
  "id": "D07",
  "name": "单机量化质量",
  "scene": "detail",
  "profile": "U02",
  "articles": ["A04"],
  "count": 3,
  "expected": ["A04"],
  "focus": "区分量化后的生成速度与模型能力变化。"
}
```

## 阅读结果

每次生成 Markdown 时会同时写入两份报告，复用同一次模型输出。例如指定 `--output result.md` 后：

- `result.md` 保存完整输入、输出、执行时间和批次汇总。
- `result-only.md` 先按首页、栏目、文章详情分组，再按有无画像分组。每个用例单独列出编号和名称，有画像时显示用户编号和角色，每个用例从 1 开始编号。推荐语不带链接，下发问题中引用的每篇文章均附输入提供的 HTTPS 链接，跳过没有输出的用例和场景。

两个文件每完成一个用例就更新一次。显式指定同名报告会覆盖这两个文件。

批量执行默认在仓库根目录的 `.runtime/recommendations/` 下生成带时间戳的 Markdown 文件，终端显示绝对路径，同时保留标准输出的 JSON。指定 `--output 文件.md` 可用于单例或批量，指定 `--output 文件.json` 仅保存 JSON。显式指定的同名报告会被覆盖。

每完成一个用例立即追加编号、名称、起止时间（含时区）、毫秒耗时、完整输入和实际输出。展开输入可查看四维画像和每篇文章的六个字段。失败时记录错误，批次结束后附汇总表。报告包含画像正文，分享前请核对数据范围。

每条用例报告包含 `recommendations` 列表，每项只有 `recommend`、`question`。报告中的 `cited` 是实际引用的文章编号，`hits` 是与参考文章 `expected` 的交集。`expected` 和人工检查要点 `focus` 均不发送给模型。参考命中仅用于对照，详情页命中当前文章不能证明实现了个性化。

`complete` 表示达到所需条数，`partial` 表示条数不足，`error` 表示请求失败。单例失败不影响其余用例，批次内有不足或失败时退出码为 1。执行进度写入标准错误。
