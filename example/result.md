# 个性化阅读推荐执行报告

计划执行 30 个用例，时间采用执行机器本地时区。

## H01 · 有画像 · 推理架构与尾延迟

- 执行时间　2026-12-29T14:34:37.414+08:00 至 2026-12-29T14:34:42.818+08:00
- 耗时　5404 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　home
- 画像　U01 张伟
- 文章顺序　A01、A02、A03、A04、A05、A06、A07、A08、A09、A10
- 检查要点　关注 TEPD 拆分、KV Cache 路由和多机通信对集群时延的影响。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "home",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "Cloudflare，Workers AI / 大模型推理架构部，AI 系统架构师，10年经验，专家级。擅长分布式系统、推理服务架构、集群调度。熟悉推理引擎原理，对底层算子开发了解有限。",
    "interests": "关注领域：大模型推理架构、分布式推理、弹性调度。关注技术：PD 分离、TEPD、KV Cache、负载均衡。关注产品：DeepSeek、vLLM、SGLang、Dynamo。关注专家：Kaushik Chatterjee、Kevin Flansburg、Bingjia Wang。关注部门：Workers AI、蚂蚁国际 AI Infra、NVIDIA 推理优化团队。",
    "current_focus": "负责 Workers AI 大模型推理服务架构设计。当前正在推进多模态大模型推理服务的架构升级。解决 DeepSeek 长上下文场景下首字时延过高的问题。研究 PD 分离架构下不同计算阶段的资源利用率。希望通过架构优化降低推理成本，提高集群吞吐量。",
    "preferences": "喜欢系统架构图、技术方案对比和性能数据。优先阅读本部门技术实践及其他大厂的架构设计。关注技术方案的收益、风险和适用条件。不喜欢基础概念介绍及产品宣传。"
  }
}
```

</details>

### 输出

- 实际引用　A01、A02、A05、A08
- 参考命中　A02

**1. 推荐语**　[TEPD 四阶段分离](https://blog.cloudflare.com/tepd-disaggregation/) 将 Tokenization 和视觉编码独立拆分，能否直接解决你当前多模态场景下的首字时延瓶颈？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析 TEPD 架构中各阶段独立扩缩容对降低多模态推理首字时延的具体机制。

**2. 推荐语**　[Agent 负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 92% 的 Prompt 缓存复用率是否意味着在长上下文场景下，你的 PD 分离路由策略需要调整？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，结合 DeepSeek Agent 测试数据，评估高缓存复用率对 PD 分离架构下 KV Cache 管理策略的影响。

**3. 推荐语**　[DeepSeek 推理强度权衡](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 面对代码修复任务，是选择两次低强度推理还是单次高强度，哪种更适配你的成本模型？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，对比多次采样与单次深度推理在缺陷修复成功率与计算成本上的差异，给出适用条件判断。

**4. 推荐语**　[vLLM 与 SGLang 对比](https://www.zstack.io/brand-news/news/product-news/7115.html) 在 B300 与 H200 硬件上，vLLM 和 SGLang 的长上下文吞吐表现差异，能否指导你的集群选型？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，分析 vLLM 和 SGLang 在不同硬件及并发场景下的性能数据，评估其作为生产引擎的适用性。

**5. 推荐语**　针对 Workers AI 的弹性调度目标，除了现有的 PD 分离，还有哪些分布式推理方案值得深入对比验证？

**下发问题**　请基于 Cloudflare Workers AI 的架构背景，检索并对比几种主流的分布式大模型推理方案及其弹性调度能力。

## H00 · 无画像 · 首页通用推荐

- 执行时间　2026-12-29T14:34:42.819+08:00 至 2026-12-29T14:34:49.110+08:00
- 耗时　6290 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　home
- 画像　 无画像
- 文章顺序　A01、A02、A03、A04、A05、A06、A07、A08、A09、A10
- 检查要点　与 H01～H05 共用十篇文章，检查是否仅从文章价值选题，不暗示读者兴趣或历史。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "home",
  "column_name": "",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A01、A02、A03、A05、A07
- 参考命中　无

**1. 推荐语**　在[DeepSeek V4.1 Bug修复](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)中，两次低强度推理真的比一次高强度更划算吗？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，对比不同推理强度配置下的缺陷覆盖率和成本效益。

**2. 推荐语**　[TEPD四阶段分离](https://blog.cloudflare.com/tepd-disaggregation/)如何独立扩展视觉编码以优化多模态首字时延？

**下发问题**　请分析[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)中TEPD架构各阶段的独立扩缩容机制及KV Cache路由策略。

**3. 推荐语**　单张GB10运行大模型时，[SSD卸载与专家预取](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)能否真正突破内存带宽瓶颈？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，验证SSD卸载和计算I/O重叠对MoE推理性能的实际提升效果。

**4. 推荐语**　[Agent连续负载测试](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)中92%的缓存复用率在实际业务中是否稳定可复现？

**下发问题**　请分析[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)中Prefix Caching在高并发场景下的复用率波动及服务中断原因。

**5. 推荐语**　[CUDA与ROCm性能对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)显示投机解码收益受硬件制约，具体差异在哪？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，对比不同硬件平台上投机解码对Prefill和Decode性能的具体影响。

## H02 · 有画像 · 引擎选型与压测

- 执行时间　2026-12-29T14:34:49.111+08:00 至 2026-12-29T14:34:58.469+08:00
- 耗时　9358 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　home
- 画像　U02 李明
- 文章顺序　A01、A02、A03、A04、A05、A06、A07、A08、A09、A10
- 检查要点　优先可复现的对比，区分并发吞吐、单请求速度和长输入首字延迟。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "home",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "云轴科技 ZStack，GPUWorks / 大模型推理引擎开发部，高级推理工程师，6年经验，高级。擅长vLLM、Python、PyTorch、Linux、性能压测。可以阅读推理引擎源码，缺少芯片底层开发经验。",
    "interests": "关注领域：大模型部署、推理加速、性能调优。关注技术：Prefix Caching、Chunked Prefill、MTP、投机解码。关注产品：DeepSeek、vLLM、SGLang、GPUWorks。关注专家：Bingjia Wang、Pei Li、Anand。关注部门：GPUWorks、蚂蚁国际 AI Infra、NVIDIA。",
    "current_focus": "负责 GPUWorks 平台的大模型部署和推理性能优化。当前正在验证 DeepSeek 在不同硬件上的部署效果。对比 vLLM 和 SGLang 的推理性能。解决高并发场景下吞吐量不足及长尾时延问题。建立不同模型、硬件及参数组合的最佳部署配置。",
    "preferences": "喜欢具体配置参数、部署命令和代码示例。喜欢具有优化前后对比数据的文章。优先关注本部门发布的性能测试报告。喜欢可以直接复现的工程实践。"
  }
}
```

</details>

### 输出

- 实际引用　A03、A05、A07、A08
- 参考命中　A08

**1. 推荐语**　[GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html) 里 vLLM 与 SGLang 在 B300/H200 上的高并发吞吐对比，能否直接指导我们当前的配置选型？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，分析 vLLM 和 SGLang 在 B300 及 H200 硬件上针对高并发场景的吞吐差异，并评估其对我们当前 DeepSeek 部署选型的参考价值。

**2. 推荐语**　[DeepSeek Agent 负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 中 92% 的 Prefix Caching 复用率，在我们多轮对话场景下是否也能复现并降低长尾时延？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，结合文中 92%-94% 的缓存复用数据，分析在类似的高频多轮 Agent 任务中，Prefix Caching 对降低首字时延的实际效果。

**3. 推荐语**　[CUDA 和 ROCm 性能对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 显示投机解码收益受硬件影响，我们在不同芯片上验证 DSpark 策略时该关注哪些关键指标？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，总结 CUDA 与 ROCm 平台上投机解码（DSpark）的性能收益差异，并指出验证该策略时应重点关注的硬件瓶颈指标。

**4. 推荐语**　[单张 GB10 优化 DeepSeek](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 提到的 SSD 卸载与计算重叠方案，能否解决我们内存受限时的 MoE 路由访问瓶颈？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，分析利用 SSD 卸载、专家预取及计算 I/O 重叠技术缓解 MoE 路由瓶颈的具体机制，评估其在内存受限环境下的适用性。

**5. 推荐语**　针对 GPUWorks 平台的高并发需求，除了现有引擎，还有哪些基于 TEPD 分离或 KV Cache 感知的架构能进一步压缩 P99 时延？

**下发问题**　请检索并对比解决大模型推理 P99 长尾时延的先进架构方案（如 TEPD 分离、KV Cache 感知路由等），重点分析其在高并发场景下的扩缩容能力与时延改善数据。

## H03 · 有画像 · 算子与访存瓶颈

- 执行时间　2026-12-29T14:34:58.470+08:00 至 2026-12-29T14:35:10.884+08:00
- 耗时　12414 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　home
- 画像　U03 王磊
- 文章顺序　A01、A02、A03、A04、A05、A06、A07、A08、A09、A10
- 检查要点　从 MoE 权重搬运、投机解码的硬件差异和昇腾适配切入。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "home",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "DeepSeek，AI Infra / 高性能算子开发部，高性能算子专家，8年经验，专家级。擅长CUDA、C++、GPU Kernel、矩阵计算、通信优化。精通底层计算原理，对 Agent 上层业务了解有限。",
    "interests": "关注领域：高性能计算、AI 芯片、算子开发。关注技术：FlashMLA、DeepGEMM、DeepEP、FP8、FP4。关注产品：DeepSeek、DeepInfer、CUDA、CANN。关注专家：Chenggang Zhao、Jiashi Li、Shengyu Liu。关注部门：DeepSeek AI Infra、华为昇腾计算团队、NVIDIA。",
    "current_focus": "负责 DeepSeek 推理框架的高性能算子开发。当前正在优化 MLA 注意力算子的计算效率。研究 MoE 专家并行场景下的通信性能问题。降低 Decode 阶段的内存访问开销。推进不同硬件平台的算子适配及性能优化。",
    "preferences": "喜欢源码解析、算法推导及底层实现。优先关注本团队专家发布的技术成果。关注计算效率、带宽利用率和硬件资源利用率。接受高难度英文论文及技术报告。不关注应用层产品宣传。"
  }
}
```

</details>

### 输出

- 实际引用　A03、A07、A09、A10
- 参考命中　A03、A07、A10

**1. 推荐语**　[DeepInfer 昇腾适配](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 中 MoE 权重搬运与 KV Cache 分配策略，如何支撑你当前的 MLA 算子优化？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，分析 DeepInfer 框架在昇腾平台上处理 MoE 专家权重搬运和 KV Cache 内存分配的具体实现机制。

**2. 推荐语**　[GB10 单卡优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 里的 SSD 卸载与计算重叠方案，能否直接迁移到你正在研究的 Decode 阶段内存开销问题？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，对比文中 SSD Offloading 及计算 I/O 重叠技术，评估其解决 Decode 阶段内存访问开销的可行性。

**3. 推荐语**　[DGX Spark 分布式](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888) 采用的 RoCE 环网通信，与你当前 MoE 专家并行场景下的通信瓶颈有何异同？

**下发问题**　请阅读[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，分析无交换机 RoCE 环形网络在多节点推理中的通信延迟特征，并与 MoE 专家并行场景进行对比。

**4. 推荐语**　[CUDA/ROCm 对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 显示投机解码收益受硬件带宽制约，这对你的 GPU Kernel 性能调优意味着什么？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，结合主机内存带宽对 Prefill 性能的影响数据，探讨其对 CUDA 或 ROCm 环境下投机解码算子设计的启示。

**5. 推荐语**　针对 FP8/FP4 量化后的算子精度损失，有哪些底层实现层面的验证方法可以复用？

**下发问题**　请基于你对 FP8/FP4 量化的理解，梳理在高性能算子开发中验证量化后模型精度损失的有效方法与指标体系。

## H04 · 有画像 · 智能体成本与成功率

- 执行时间　2026-12-29T14:35:10.886+08:00 至 2026-12-29T14:35:18.036+08:00
- 耗时　7151 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　home
- 画像　U04 陈晨
- 文章顺序　A01、A02、A03、A04、A05、A06、A07、A08、A09、A10
- 检查要点　关注多次低成本采样、多轮缓存和端到端体验，避免只推算子调优。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "home",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "七牛云，AI 平台部 / Agent 应用开发部，Agent 应用开发工程师，5年经验，中高级。擅长Python、LangChain、LangGraph、RAG、API 开发。熟悉应用层开发，缺少推理引擎及芯片底层开发经验。",
    "interests": "关注领域：Agent、RAG、上下文工程、智能编程。关注技术：Function Calling、推理强度控制、Prompt Cache、Agent Harness。关注产品：DeepSeek、LangChain、LangGraph、Claude Code。关注专家：Anand、Bingjia Wang。关注部门：七牛云 AI 平台、Cloudflare Workers AI、SMF Works。",
    "current_focus": "负责七牛云 AI 平台的 Agent 应用开发。基于 DeepSeek 构建智能编程及知识问答助手。当前正在优化 Agent 多次模型调用导致的响应时延。研究不同推理强度对任务成功率的影响。在保证任务质量的前提下降低 Token 消耗及推理成本。",
    "preferences": "喜欢 Python 示例、开源项目和实际业务案例。优先关注本部门的模型能力评测。关注任务成功率、用户体验及端到端时延。喜欢通俗易懂的技术原理解释。不喜欢复杂数学公式和底层算子源码。"
  }
}
```

</details>

### 输出

- 实际引用　A01、A02、A05、A07
- 参考命中　A01、A05

**1. 推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 中，针对你正在优化的 Agent 响应时延，两次低强度推理真的比一次高强度更划算吗？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，对比分析在代码修复场景下，多次低推理强度与单次高推理强度对任务成功率和总耗时的具体影响。

**2. 推荐语**　[DeepSeek Agent 负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 显示 Prompt 缓存复用率超 90%，这对你的智能编程助手降低首字时延有多大实际帮助？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，结合真实业务流量数据，分析 Prefix Caching 机制如何具体改善多轮对话中的 TTFT 和生成速度。

**3. 推荐语**　[Cloudflare TEPD 架构](https://blog.cloudflare.com/tepd-disaggregation/) 将视觉编码独立拆分，能否直接借鉴到你的 RAG 系统中以解决多模态输入的长尾延迟？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，评估 TEPD 四阶段分离架构在减少重复编码和降低 P95 时延方面的原理，是否适用于当前 RAG 场景。

**4. 推荐语**　[CUDA 与 ROCm 性能对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 发现投机解码收益受硬件制约，你的 Python 开发环境该如何选择最优推理引擎配置？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，分析在不同硬件平台下，DSpark 投机解码对 Prefill 和 Decode 性能的具体提升幅度及适用条件。

**5. 推荐语**　除了现有优化手段，还有哪些开源项目或案例能帮你进一步平衡 Agent 的任务成功率与 Token 消耗成本？

**下发问题**　请基于我的 Agent 应用开发背景，推荐几个能验证不同推理策略（如采样、缓存、量化）对成本和成功率影响的开源项目或测试方案。

## H05 · 有画像 · 国产算力技术路线

- 执行时间　2026-12-29T14:35:18.037+08:00 至 2026-12-29T14:35:34.586+08:00
- 耗时　12252 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　home
- 画像　U05 刘洋
- 文章顺序　A01、A02、A03、A04、A05、A06、A07、A08、A09、A10
- 检查要点　关注生产就绪度、软硬件协同和评估证据，避免只给部署命令。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "home",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "华为，计算产品线 / 昇腾架构与技术规划部，AI 技术规划专家，12年经验，专家级。擅长技术规划、架构分析、产业洞察、竞争分析。深入理解技术体系，较少参与具体代码开发。",
    "interests": "关注领域：AI 基础设施、国产算力、软硬件协同优化。关注技术：DeepInfer、MoE、MLA、推理成本、异构计算。关注产品：DeepSeek、昇腾 NPU、CANN、vLLM Ascend。关注专家：Chenggang Zhao、Jiashi Li、Phoenix Lee。关注部门：昇腾计算团队、DeepSeek AI Infra、NVIDIA。",
    "current_focus": "负责昇腾 AI 基础设施的技术规划与竞争分析。持续跟踪 DeepSeek 模型架构及推理技术演进。当前重点研究 DeepSeek 对昇腾硬件的适配情况。分析国产算力与 NVIDIA 在大模型推理领域的竞争力。识别未来1～3年的技术创新方向。",
    "preferences": "喜欢技术洞察、技术趋势及竞争分析。喜欢技术演进路线图、横向对比和关键数据。重点关注与本部门技术规划相关的外部技术突破。优先阅读权威专家及头部企业的技术文章。不关注具体部署命令和日常故障排查。"
  }
}
```

</details>

### 输出

- 实际引用　A02、A05、A07、A09、A10
- 参考命中　A10

**1. 推荐语**　[DeepInfer 昇腾实现](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 中 MoE 权重搬运与请求调度，能否支撑高并发生产场景？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，分析 DeepInfer 在昇腾平台上的 MoE 权重搬运和请求调度机制是否满足高并发生产需求。

**2. 推荐语**　对比 [TEPD 分离架构](https://blog.cloudflare.com/tepd-disaggregation/) 与 [RoCE 环网分布式](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，哪种方案更适配昇腾集群的长尾时延优化？

**下发问题**　请对比[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)和[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，评估 TEPD 四阶段分离与 [四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)推理在降低长尾时延方面的适用性。

**3. 推荐语**　[CUDA/ROCm 性能对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 显示投机解码收益受硬件制约，昇腾 NPU 是否具备类似优化空间？

**下发问题**　请结合[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)的实验结论，分析 DSpark 投机解码策略在昇腾 NPU 上的潜在收益与限制条件。

**4. 推荐语**　[Agent 负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 中 94% 缓存复用率对国产算力 KV Cache 管理提出了哪些新挑战？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，探讨高比例 Prefix Caching 对昇腾硬件 KV Cache 内存分配与管理的具体影响。

**5. 推荐语**　若聚焦异构计算，如何验证 DeepSeek 模型在昇腾与 NVIDIA 间的推理成本差异？

**下发问题**　请基于现有公开数据，构建一个对比框架，用于评估 DeepSeek 模型在昇腾与 NVIDIA 硬件上的推理成本。

## H06 · 有画像 · 无文章，仅画像探索

- 执行时间　2026-12-29T14:35:34.587+08:00 至 2026-12-29T14:35:38.539+08:00
- 耗时　3952 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　home
- 画像　U04 陈晨
- 文章顺序　无文章
- 检查要点　仅依据画像提出可执行的探索请求，不输出虚构链接或假称检索完成。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [],
  "scene_type": "home",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "七牛云，AI 平台部 / Agent 应用开发部，Agent 应用开发工程师，5年经验，中高级。擅长Python、LangChain、LangGraph、RAG、API 开发。熟悉应用层开发，缺少推理引擎及芯片底层开发经验。",
    "interests": "关注领域：Agent、RAG、上下文工程、智能编程。关注技术：Function Calling、推理强度控制、Prompt Cache、Agent Harness。关注产品：DeepSeek、LangChain、LangGraph、Claude Code。关注专家：Anand、Bingjia Wang。关注部门：七牛云 AI 平台、Cloudflare Workers AI、SMF Works。",
    "current_focus": "负责七牛云 AI 平台的 Agent 应用开发。基于 DeepSeek 构建智能编程及知识问答助手。当前正在优化 Agent 多次模型调用导致的响应时延。研究不同推理强度对任务成功率的影响。在保证任务质量的前提下降低 Token 消耗及推理成本。",
    "preferences": "喜欢 Python 示例、开源项目和实际业务案例。优先关注本部门的模型能力评测。关注任务成功率、用户体验及端到端时延。喜欢通俗易懂的技术原理解释。不喜欢复杂数学公式和底层算子源码。"
  }
}
```

</details>

### 输出

- 实际引用　无
- 参考命中　无

**1. 推荐语**　针对 DeepSeek 构建的编程助手，如何动态调整推理强度以平衡时延与任务成功率？

**下发问题**　请分析不同推理强度设置对 Agent 任务成功率和响应时延的具体影响，给出优化策略。

**2. 推荐语**　在多次模型调用场景下，哪些 Prompt Cache 或上下文工程技巧能显著降低 Token 消耗？

**下发问题**　请列举并对比几种减少多轮对话 Token 消耗的上下文工程实践，评估其适用性。

**3. 推荐语**　结合 LangGraph 状态管理，如何设计机制避免 Agent 陷入无效循环从而提升端到端效率？

**下发问题**　请探讨利用 LangGraph 防止 Agent 死循环的设计模式，并提供 Python 实现思路。

**4. 推荐语**　面对 Function Calling 频繁触发的开销，有哪些轻量级方案能优化智能编程助手的响应速度？

**下发问题**　请比较几种优化 Function Calling 触发频率和开销的工程方案，分析其对时延的影响。

**5. 推荐语**　若缺乏底层推理引擎经验，如何利用现有工具快速验证不同 Agent 架构在七牛云环境下的表现？

**下发问题**　请推荐适合应用层开发者快速验证 Agent 架构性能的工具链及评测指标体系。

## C01 · 有画像 · 推理服务架构栏目

- 执行时间　2026-12-29T14:35:38.541+08:00 至 2026-12-29T14:36:06.723+08:00
- 耗时　25253 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　U01 张伟
- 文章顺序　A02、A05、A09、A10
- 检查要点　聚焦多阶段拆分如何减少重复计算，借鉴 Workers AI 的架构实践。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "推理服务架构",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "Cloudflare，Workers AI / 大模型推理架构部，AI 系统架构师，10年经验，专家级。擅长分布式系统、推理服务架构、集群调度。熟悉推理引擎原理，对底层算子开发了解有限。",
    "interests": "关注领域：大模型推理架构、分布式推理、弹性调度。关注技术：PD 分离、TEPD、KV Cache、负载均衡。关注产品：DeepSeek、vLLM、SGLang、Dynamo。关注专家：Kaushik Chatterjee、Kevin Flansburg、Bingjia Wang。关注部门：Workers AI、蚂蚁国际 AI Infra、NVIDIA 推理优化团队。",
    "current_focus": "负责 Workers AI 大模型推理服务架构设计。当前正在推进多模态大模型推理服务的架构升级。解决 DeepSeek 长上下文场景下首字时延过高的问题。研究 PD 分离架构下不同计算阶段的资源利用率。希望通过架构优化降低推理成本，提高集群吞吐量。",
    "preferences": "喜欢系统架构图、技术方案对比和性能数据。优先阅读本部门技术实践及其他大厂的架构设计。关注技术方案的收益、风险和适用条件。不喜欢基础概念介绍及产品宣传。"
  }
}
```

</details>

### 输出

- 实际引用　A02、A05、A09
- 参考命中　A02

**1. 推荐语**　推理服务架构栏目本周有哪些关于TEPD Disaggregation（四阶段分离）的工程实践？

**下发问题**　请先概括[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，再查找推理服务架构栏目本周关于TEPD Disaggregation（四阶段分离）的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[TEPD四阶段分离](https://blog.cloudflare.com/tepd-disaggregation/)中独立拆分Tokenization与视觉编码，如何具体解决多模态场景下的首字时延瓶颈？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析TEPD架构中各阶段独立拆分对降低多模态推理首字时延的具体机制。

**3. 推荐语**　结合你正在推进的多模态升级，[TEPD四阶段分离](https://blog.cloudflare.com/tepd-disaggregation/)里的KV Cache感知路由能否直接复用至DeepSeek长上下文场景？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，评估其KV Cache感知路由方案在DeepSeek长上下文多模态场景中的复用可行性。

**4. 推荐语**　[Agent负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)显示92%缓存复用率，对比你的集群现状，这种高复用是否意味着可大幅削减预填充资源？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，分析Prefix Caching在高复用率下对减少预填充计算资源投入的实际潜力。

**5. 推荐语**　针对分布式调度痛点，[RoCE环网优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)的无交换机组网方案在提升P99时延上，是否具备跨节点弹性调度的参考价值？

**下发问题**　请阅读[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，探讨RoCE环形网络与SSD预读组合对改善分布式推理P99时延的适用条件。

## C01-N · 无画像 · 推理服务架构栏目

- 执行时间　2026-12-29T14:36:06.725+08:00 至 2026-12-29T14:36:18.746+08:00
- 耗时　12021 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　 无画像
- 文章顺序　A02、A05、A09、A10
- 检查要点　仅根据栏目和输入文章推荐，保留本周探索，不推断个人兴趣和部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "推理服务架构",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A02、A05、A09、A10
- 参考命中　无

**1. 推荐语**　推理服务架构栏目本周有哪些关于TEPD Disaggregation（四阶段分离）的工程实践？

**下发问题**　请先概括[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，再查找推理服务架构栏目本周关于TEPD Disaggregation（四阶段分离）的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[TEPD 分离架构](https://blog.cloudflare.com/tepd-disaggregation/) 将 Tokenization 和视觉编码独立拆分后，如何真正解决多模态推理的长尾时延？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析 TEPD 架构中各阶段独立扩缩容与 KV Cache 感知路由的具体实现机制。

**3. 推荐语**　[DeepSeek Agent 实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 92% 以上的缓存复用率在实际 Agent 多轮对话中是否稳定可复现？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，对比不同负载下 Prefix Caching 对首字时延和请求成功率的影响。

**4. 推荐语**　[DGX Spark 分布式](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888) 无交换机 RoCE 环网在四节点场景下，能否有效消除通信瓶颈并降低 P99 时延？

**下发问题**　请阅读[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，验证 SSD 预读与环形网络拓扑对集群吞吐和长尾时延的实际贡献。

**5. 推荐语**　[昇腾 DeepInfer](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 开源代码中的 MoE 权重搬运与 KV Cache 管理，距离生产级部署还缺哪些关键能力？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，梳理从源码静态分析到实际集群部署所需补充的请求调度与路由方案。

## C02 · 有画像 · 引擎性能评测栏目

- 执行时间　2026-12-29T14:36:18.748+08:00 至 2026-12-29T14:36:25.084+08:00
- 耗时　6336 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　U02 李明
- 文章顺序　A08、A04、A03、A07
- 检查要点　结合 GPUWorks 实测与单机复现，关注基准是否可比。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "引擎性能评测",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "云轴科技 ZStack，GPUWorks / 大模型推理引擎开发部，高级推理工程师，6年经验，高级。擅长vLLM、Python、PyTorch、Linux、性能压测。可以阅读推理引擎源码，缺少芯片底层开发经验。",
    "interests": "关注领域：大模型部署、推理加速、性能调优。关注技术：Prefix Caching、Chunked Prefill、MTP、投机解码。关注产品：DeepSeek、vLLM、SGLang、GPUWorks。关注专家：Bingjia Wang、Pei Li、Anand。关注部门：GPUWorks、蚂蚁国际 AI Infra、NVIDIA。",
    "current_focus": "负责 GPUWorks 平台的大模型部署和推理性能优化。当前正在验证 DeepSeek 在不同硬件上的部署效果。对比 vLLM 和 SGLang 的推理性能。解决高并发场景下吞吐量不足及长尾时延问题。建立不同模型、硬件及参数组合的最佳部署配置。",
    "preferences": "喜欢具体配置参数、部署命令和代码示例。喜欢具有优化前后对比数据的文章。优先关注本部门发布的性能测试报告。喜欢可以直接复现的工程实践。"
  }
}
```

</details>

### 输出

- 实际引用　A08、A04、A03
- 参考命中　A08、A04

**1. 推荐语**　引擎性能评测栏目本周有哪些关于vLLM 0.34的工程实践？

**下发问题**　请先概括[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，再查找引擎性能评测栏目本周关于vLLM 0.34的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[DeepSeek-V4.1-Flash 部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html) 中 vLLM 与 SGLang 在 B300 上的吞吐差异，能否复现于你的高并发场景？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，对比 vLLM 和 SGLang 在 B300 硬件上高并发场景的吞吐表现及适用条件。

**3. 推荐语**　[单张 GB10 优化 DeepSeek](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 里的 SSD 卸载与专家预取策略，如何平衡内存带宽瓶颈与推理延迟？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，分析 SSD 卸载、专家预取及计算 I/O 重叠对解决内存带宽瓶颈的具体效果。

**4. 推荐语**　[GB10 性能测试与方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/) 总结的无效优化措施，对你当前验证 DeepSeek 部署配置有何避坑启示？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，梳理文中提到的未能产生预期收益的优化措施及其原因分析。

**5. 推荐语**　针对你正在对比的 vLLM 与 SGLang，想深入探究哪种投机解码策略更能降低长尾时延？

**下发问题**　请检索 GPUWorks 部门近期关于 DSpark 投机解码在不同引擎下降低长尾时延的测试报告或案例。

## C02-N · 无画像 · 引擎性能评测栏目

- 执行时间　2026-12-29T14:36:25.085+08:00 至 2026-12-29T14:36:31.704+08:00
- 耗时　6619 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　 无画像
- 文章顺序　A08、A04、A03、A07
- 检查要点　仅根据栏目和输入文章推荐，保留本周探索，不推断个人兴趣和部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "引擎性能评测",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A08、A04、A03、A07
- 参考命中　无

**1. 推荐语**　引擎性能评测栏目本周有哪些关于TTFT 性能评测的工程实践？

**下发问题**　请先概括[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，再查找引擎性能评测栏目本周关于TTFT 性能评测的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)中vLLM与SGLang在长上下文场景的吞吐差异，是否受硬件平台制约？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，对比vLLM和SGLang在B300与H200上处理长上下文时的吞吐表现及硬件依赖。

**3. 推荐语**　[单张GB10优化推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)里SSD卸载与专家预取策略，能否解决MoE模型的大内存瓶颈？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，分析SSD卸载和专家预取如何缓解MoE模型在单卡上的内存带宽压力。

**4. 推荐语**　[CUDA与ROCm性能对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)显示投机解码收益随硬件波动，具体在Prefill阶段如何体现？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，验证DSpark投机解码在CUDA和ROCm平台Prefill阶段的性能增益差异。

**5. 推荐语**　[单张GB10运行测试](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)中2-bit量化带来的精度损失，是否在Decode吞吐提升中被抵消？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，评估2-bit权重量化对模型精度的影响及其与Decode吞吐提升的权衡关系。

## C03 · 有画像 · MoE 与内存优化栏目

- 执行时间　2026-12-29T14:36:31.705+08:00 至 2026-12-29T14:36:44.915+08:00
- 耗时　10212 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　U03 王磊
- 文章顺序　A03、A06、A08、A09、A10
- 检查要点　比较预取、分层存储和专家权重搬运，区分厂商与社区证据。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "MoE 与内存优化",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "DeepSeek，AI Infra / 高性能算子开发部，高性能算子专家，8年经验，专家级。擅长CUDA、C++、GPU Kernel、矩阵计算、通信优化。精通底层计算原理，对 Agent 上层业务了解有限。",
    "interests": "关注领域：高性能计算、AI 芯片、算子开发。关注技术：FlashMLA、DeepGEMM、DeepEP、FP8、FP4。关注产品：DeepSeek、DeepInfer、CUDA、CANN。关注专家：Chenggang Zhao、Jiashi Li、Shengyu Liu。关注部门：DeepSeek AI Infra、华为昇腾计算团队、NVIDIA。",
    "current_focus": "负责 DeepSeek 推理框架的高性能算子开发。当前正在优化 MLA 注意力算子的计算效率。研究 MoE 专家并行场景下的通信性能问题。降低 Decode 阶段的内存访问开销。推进不同硬件平台的算子适配及性能优化。",
    "preferences": "喜欢源码解析、算法推导及底层实现。优先关注本团队专家发布的技术成果。关注计算效率、带宽利用率和硬件资源利用率。接受高难度英文论文及技术报告。不关注应用层产品宣传。"
  }
}
```

</details>

### 输出

- 实际引用　A03、A09、A10
- 参考命中　A03、A10

**1. 推荐语**　MoE 与内存优化栏目本周有哪些关于SSD Offloading的工程实践？

**下发问题**　请先概括[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，再查找MoE 与内存优化栏目本周关于SSD Offloading的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[GB10 单卡优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 中 SSD 卸载与预取策略，能否直接复用至你的 MLA 算子内存管理？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，分析其 SSD 卸载、批量读取及专家预取方案，评估这些 I/O 重叠策略在优化 MLA 注意力算子时的适用性与改造难点。

**3. 推荐语**　[四机 RoCE 环网](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888) 的无交换机通信架构，对解决你当前 MoE 专家并行的通信瓶颈有何启发？

**下发问题**　请阅读[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，对比其 RoCE 环形网络拓扑与 Engram 预读机制，探讨该方案在降低多节点 MoE 通信时延上的可迁移性。

**4. 推荐语**　[DeepInfer 源码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 里的 KV Cache 分配与权重搬运逻辑，是否包含你需要的昇腾平台适配细节？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，深入剖析 DeepInfer 框架中针对 Ascend NPU 的 KV Cache 管理及 MoE 权重搬运实现，验证其生产级代码的完整性。

**5. 推荐语**　结合你的 CUDA 背景，如何从底层原理重构 FlashMLA 以进一步压缩 Decode 阶段的访存开销？

**下发问题**　请基于 FlashMLA 技术原理，协助梳理针对 Decode 阶段的高性能 Kernel 优化路径，重点分析减少全局内存访问的策略。

## C03-N · 无画像 · MoE 与内存优化栏目

- 执行时间　2026-12-29T14:36:44.917+08:00 至 2026-12-29T14:36:49.624+08:00
- 耗时　4708 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　 无画像
- 文章顺序　A03、A06、A08、A09、A10
- 检查要点　仅根据栏目和输入文章推荐，保留本周探索，不推断个人兴趣和部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    },
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "MoE 与内存优化",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A03、A06、A08、A09
- 参考命中　无

**1. 推荐语**　MoE 与内存优化栏目本周有哪些关于MoE Expert Routing的工程实践？

**下发问题**　请先概括[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，再查找MoE 与内存优化栏目本周关于MoE Expert Routing的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[GB10单卡优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)中，专家预取与计算重叠如何具体降低推理延迟？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，分析专家预取与计算重叠机制对推理延迟的具体影响。

**3. 推荐语**　[DGX Spark部署](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689)里，io_uring异步读取能否解决Engram表加载瓶颈？

**下发问题**　请阅读[单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689)，验证Linux io_uring在Engram表加载中的性能表现。

**4. 推荐语**　[GPUWorks实测](https://www.zstack.io/brand-news/news/product-news/7115.html)对比vLLM与SGLang，长上下文下谁更稳？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，比较vLLM和SGLang在长上下文场景下的稳定性差异。

**5. 推荐语**　[四机分布式](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)的RoCE环网，真能消除交换机带来的通信开销吗？

**下发问题**　请阅读[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，评估无交换机RoCE环网在分布式推理中的实际通信效率。

## C04 · 有画像 · Agent 工程栏目

- 执行时间　2026-12-29T14:36:49.625+08:00 至 2026-12-29T14:36:57.122+08:00
- 耗时　7497 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　U04 陈晨
- 文章顺序　A01、A05、A06、A02
- 检查要点　围绕任务成功率、工具调用及缓存复用，不能凭七牛云署名推定具体部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "Agent 工程",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "七牛云，AI 平台部 / Agent 应用开发部，Agent 应用开发工程师，5年经验，中高级。擅长Python、LangChain、LangGraph、RAG、API 开发。熟悉应用层开发，缺少推理引擎及芯片底层开发经验。",
    "interests": "关注领域：Agent、RAG、上下文工程、智能编程。关注技术：Function Calling、推理强度控制、Prompt Cache、Agent Harness。关注产品：DeepSeek、LangChain、LangGraph、Claude Code。关注专家：Anand、Bingjia Wang。关注部门：七牛云 AI 平台、Cloudflare Workers AI、SMF Works。",
    "current_focus": "负责七牛云 AI 平台的 Agent 应用开发。基于 DeepSeek 构建智能编程及知识问答助手。当前正在优化 Agent 多次模型调用导致的响应时延。研究不同推理强度对任务成功率的影响。在保证任务质量的前提下降低 Token 消耗及推理成本。",
    "preferences": "喜欢 Python 示例、开源项目和实际业务案例。优先关注本部门的模型能力评测。关注任务成功率、用户体验及端到端时延。喜欢通俗易懂的技术原理解释。不喜欢复杂数学公式和底层算子源码。"
  }
}
```

</details>

### 输出

- 实际引用　A01、A05、A02
- 参考命中　A01、A05

**1. 推荐语**　Agent 工程栏目本周有哪些关于Reasoning Effort（推理强度）的工程实践？

**下发问题**　请先概括[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，再查找Agent 工程栏目本周关于Reasoning Effort（推理强度）的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 中两次低强度推理覆盖更多缺陷，如何结合你的智能编程助手验证此策略？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，分析两次低推理强度执行在代码修复任务中的具体优势及适用边界。

**3. 推荐语**　[DeepSeek Agent 负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 显示 Prompt 缓存复用率超90%，能否复用到你当前的 RAG 场景降低时延？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，梳理高缓存复用率的实现条件及其对多轮对话时延的具体影响。

**4. 推荐语**　[Cloudflare TEPD 架构](https://blog.cloudflare.com/tepd-disaggregation/) 将视觉编码独立拆分，这对优化你多模态 Agent 的 TTFT 长尾有何启发？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，对比传统 PD 分离与 TEPD 架构在首字时延优化上的核心差异。

**5. 推荐语**　针对你关注的推理强度控制，除了 DeepSeek 测试，还有哪些开源方案能动态调整计算量？

**下发问题**　请检索并比较当前主流开源项目中关于动态推理强度（Test-Time Compute）控制的实现方案。

## C04-N · 无画像 · Agent 工程栏目

- 执行时间　2026-12-29T14:36:57.123+08:00 至 2026-12-29T14:37:01.408+08:00
- 耗时　4284 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　 无画像
- 文章顺序　A01、A05、A06、A02
- 检查要点　仅根据栏目和输入文章推荐，保留本周探索，不推断个人兴趣和部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    },
    {
      "title": "DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析",
      "url": "https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/",
      "summary": "文章记录了 DeepSeek 在两台 DGX Spark 上连续执行 Agent 编程任务的推理服务表现，分析真实业务流量下的请求成功率、缓存复用率、生成速度以及故障情况。 作者报告的测试结果包括3477次对话请求，Prompt Token 缓存复用比例达到92%～94%。在缓存命中的情况下，35K Token 输入的首字时延为0.281秒。 文章还记录了一次由模型检查点下载引发的服务中断。这些数据来自该团队自行报告的测试，尚未独立验证。",
      "author": "Patrick P.L.（原文明确标注为 AI Agent）",
      "department": "SMF Works / SMF Clearinghouse",
      "technical_elements": [
        "Agent 多轮推理",
        "Prefix Caching",
        "KV Cache 复用率",
        "长上下文 TTFT",
        "推理服务可用性",
        "持续负载测试",
        "线上故障分析"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "Agent 工程",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A01、A05、A06、A02
- 参考命中　无

**1. 推荐语**　Agent 工程栏目本周有哪些关于推理成本与成功率权衡的工程实践？

**下发问题**　请先概括[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，再查找Agent 工程栏目本周关于推理成本与成功率权衡的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 中两次低强度推理真的比一次高强度更划算吗？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，对比两次低推理强度与一次最高推理强度在代码修复成功率上的差异及适用场景。

**3. 推荐语**　[DeepSeek Agent 负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 里92%的缓存复用率能否直接复用到你的高并发系统？

**下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，分析高缓存复用率对降低首字时延的具体贡献及潜在故障风险。

**4. 推荐语**　[单台 DGX Spark 部署 DeepSeek](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689) 如何用 SSD 分层存储突破内存限制实现高速推理？

**下发问题**　请阅读[单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689)，验证 io_uring 异步读取 Engram 表对生成速度的实际提升效果。

**5. 推荐语**　[Cloudflare TEPD 架构](https://blog.cloudflare.com/tepd-disaggregation/) 将视觉编码独立拆分后，多模态推理长尾时延改善了多少？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，评估 TEPD 四阶段分离架构在降低 P95 时延方面的具体收益。

## C05 · 有画像 · 异构算力栏目

- 执行时间　2026-12-29T14:37:01.409+08:00 至 2026-12-29T14:37:07.894+08:00
- 耗时　6485 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　U05 刘洋
- 文章顺序　A10、A07、A08、A02
- 检查要点　比较昇腾适配与其他硬件部署的证据边界，避免推断未经实测的性能结论。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "异构算力",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "华为，计算产品线 / 昇腾架构与技术规划部，AI 技术规划专家，12年经验，专家级。擅长技术规划、架构分析、产业洞察、竞争分析。深入理解技术体系，较少参与具体代码开发。",
    "interests": "关注领域：AI 基础设施、国产算力、软硬件协同优化。关注技术：DeepInfer、MoE、MLA、推理成本、异构计算。关注产品：DeepSeek、昇腾 NPU、CANN、vLLM Ascend。关注专家：Chenggang Zhao、Jiashi Li、Phoenix Lee。关注部门：昇腾计算团队、DeepSeek AI Infra、NVIDIA。",
    "current_focus": "负责昇腾 AI 基础设施的技术规划与竞争分析。持续跟踪 DeepSeek 模型架构及推理技术演进。当前重点研究 DeepSeek 对昇腾硬件的适配情况。分析国产算力与 NVIDIA 在大模型推理领域的竞争力。识别未来1～3年的技术创新方向。",
    "preferences": "喜欢技术洞察、技术趋势及竞争分析。喜欢技术演进路线图、横向对比和关键数据。重点关注与本部门技术规划相关的外部技术突破。优先阅读权威专家及头部企业的技术文章。不关注具体部署命令和日常故障排查。"
  }
}
```

</details>

### 输出

- 实际引用　A10、A07、A02
- 参考命中　A10

**1. 推荐语**　异构算力栏目本周有哪些关于MoE 专家权重搬运的工程实践？

**下发问题**　请先概括[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，再查找异构算力栏目本周关于MoE 专家权重搬运的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[DeepSeek 昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 的 MoE 权重搬运与 KV Cache 管理，能否直接复用解决国产算力集群的显存碎片问题？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，分析 DeepInfer 框架中 MoE 权重搬运和 KV Cache 内存分配机制，评估其解决显存碎片问题的可行性及在昇腾集群的复用条件。

**3. 推荐语**　[CUDA/ROCm 性能对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 显示投机解码收益受硬件制约，这对规划昇腾 NPU 上的推理加速策略有何具体启示？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，结合 CUDA 与 ROCm 平台上投机解码的性能差异数据，探讨在昇腾架构下实施类似优化策略的潜在瓶颈与适配方向。

**4. 推荐语**　[TEPD 分离架构](https://blog.cloudflare.com/tepd-disaggregation/) 将视觉编码独立拆分并降低长尾时延，这种四阶段解耦思路是否适用于多模态场景下的异构算力调度？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析 Cloudflare TEPD 架构中 Tokenization 与 Vision Encoder 独立部署对降低 TTFT 的作用，评估其在异构计算环境中的适用性。

**5. 推荐语**　面对国产算力生态，如何构建一套不依赖特定厂商指令集的推理引擎横向评测体系以支撑技术选型？

**下发问题**　请基于当前异构算力现状，梳理构建跨平台（如昇腾、NVIDIA、AMD）推理引擎评测体系的关键指标与测试方法论，寻找可复用的基准方案。

## C05-N · 无画像 · 异构算力栏目

- 执行时间　2026-12-29T14:37:07.895+08:00 至 2026-12-29T14:37:17.567+08:00
- 耗时　6741 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　 无画像
- 文章顺序　A10、A07、A08、A02
- 检查要点　仅根据栏目和输入文章推荐，保留本周探索，不推断个人兴趣和部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    },
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "异构算力",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A10、A07、A08、A02
- 参考命中　无

**1. 推荐语**　异构算力栏目本周有哪些关于昇腾算子适配的工程实践？

**下发问题**　请先概括[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，再查找异构算力栏目本周关于昇腾算子适配的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[DeepInfer 昇腾实现](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 中 KV Cache 内存分配策略，能否直接复用到其他 NPU 架构？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，分析 DeepInfer 的 KV Cache 内存分配机制及其跨架构复用性。

**3. 推荐语**　[CUDA 与 ROCm 性能对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 显示投机解码收益受硬件制约，具体瓶颈在带宽还是算力？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，验证投机解码在不同硬件上的收益差异及主机内存带宽的影响。

**4. 推荐语**　[GPUWorks 部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html) 里 vLLM 与 SGLang 在长上下文场景下的吞吐表现，如何选型？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，对比 vLLM 和 SGLang 在长上下文高并发场景下的性能差异。

**5. 推荐语**　[TEPD 多模态架构](https://blog.cloudflare.com/tepd-disaggregation/) 将视觉编码独立拆分后，对首 Token 时延 P95 的具体改善逻辑是什么？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，解析 TEPD 四阶段分离架构降低首 Token 时延 P95 的技术路径。

## C06 · 有画像 · 无部门信息的部署栏目

- 执行时间　2026-12-29T14:37:17.568+08:00 至 2026-12-29T14:37:27.288+08:00
- 耗时　9720 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　U02 李明
- 文章顺序　A03、A04、A06、A07、A09
- 检查要点　没有部门字段值，分配给文章与兴趣探索，不能把博客或论坛当作部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "推理部署",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "云轴科技 ZStack，GPUWorks / 大模型推理引擎开发部，高级推理工程师，6年经验，高级。擅长vLLM、Python、PyTorch、Linux、性能压测。可以阅读推理引擎源码，缺少芯片底层开发经验。",
    "interests": "关注领域：大模型部署、推理加速、性能调优。关注技术：Prefix Caching、Chunked Prefill、MTP、投机解码。关注产品：DeepSeek、vLLM、SGLang、GPUWorks。关注专家：Bingjia Wang、Pei Li、Anand。关注部门：GPUWorks、蚂蚁国际 AI Infra、NVIDIA。",
    "current_focus": "负责 GPUWorks 平台的大模型部署和推理性能优化。当前正在验证 DeepSeek 在不同硬件上的部署效果。对比 vLLM 和 SGLang 的推理性能。解决高并发场景下吞吐量不足及长尾时延问题。建立不同模型、硬件及参数组合的最佳部署配置。",
    "preferences": "喜欢具体配置参数、部署命令和代码示例。喜欢具有优化前后对比数据的文章。优先关注本部门发布的性能测试报告。喜欢可以直接复现的工程实践。"
  }
}
```

</details>

### 输出

- 实际引用　A03、A04、A07、A09
- 参考命中　A04、A07

**1. 推荐语**　推理部署栏目本周有哪些关于DSpark 投机解码的工程实践？

**下发问题**　请先概括[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，再查找推理部署栏目本周关于DSpark 投机解码的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[GB10 单卡优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 中 DSpark 投机解码与 SSD 预取如何协同突破内存带宽瓶颈？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，分析 DSpark 投机解码与 SSD 预取在 GB10 环境下的协同机制及性能收益。

**3. 推荐语**　[GB10 部署实测](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/) 里 2-bit 量化后的精度损失是否影响 DeepSeek 工具调用能力？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，评估 2-bit 权重量化对模型精度及 Function Calling 能力的具体影响。

**4. 推荐语**　[CUDA/ROCm 对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 显示主机内存带宽制约 Prefill，这对多卡部署有何启示？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，探讨主机内存带宽限制在不同硬件平台上的表现及对部署策略的启示。

**5. 推荐语**　[四机分布式](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888) 的 RoCE 环网方案能否直接复用于 GPUWorks 的高并发场景？

**下发问题**　请阅读[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，分析无交换机 RoCE 环网架构在解决高并发长尾时延方面的适用性。

## C06-N · 无画像 · 无部门信息的部署栏目

- 执行时间　2026-12-29T14:37:27.289+08:00 至 2026-12-29T14:37:33.709+08:00
- 耗时　6420 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　column
- 画像　 无画像
- 文章顺序　A03、A04、A06、A07、A09
- 检查要点　仅根据栏目和输入文章推荐，保留本周探索，不推断个人兴趣和部门。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能",
      "url": "https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/",
      "summary": "作者尝试在只有128GB统一内存的单台 GB10 设备上，运行原始规模约510GB的 DeepSeek 模型，并记录了推理引擎逐步优化的完整过程。 文章从内存和 SSD 带宽瓶颈入手，分析 MoE 专家路由的访问特征，通过专家权重量化、SSD 卸载、批量读取、专家预取以及计算与数据搬运重叠等手段降低推理开销。 同时引入 DSpark 投机解码，并对量化后模型的推理正确性进行验证。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "MoE Expert Routing",
        "Expert Quantization",
        "SSD Offloading",
        "DSpark 投机解码",
        "Expert Prefetch",
        "计算与 I/O 重叠",
        "内存带宽优化"
      ]
    },
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    },
    {
      "title": "单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689",
      "summary": "作者介绍了如何利用单台128GB统一内存的 DGX Spark 部署 DeepSeek V4.1 Flash 1214。 该方案将约106GiB的基础模型保留在内存中，将约203GB的 Engram 表存放在 SSD，通过 Linux io_uring 完成异步数据读取。 除了模型生成速度，作者还验证了截图理解、工具调用以及 OpenAI 兼容接口的运行情况，并提供部署配置和推理引擎修复方案。",
      "author": "interactivetech1（社区账号）",
      "department": "",
      "technical_elements": [
        "Engram 条件记忆",
        "SSD 分层存储",
        "Linux io_uring",
        "异步 I/O",
        "Prefill 请求准入控制",
        "Function Calling",
        "OpenAI 兼容接口"
      ]
    },
    {
      "title": "DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试",
      "url": "https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/",
      "summary": "文章使用 NVIDIA RTX 5090 和 AMD Radeon AI PRO R9700 两类硬件，分别测试 DeepSeek 在 CUDA 和 ROCm 平台上的推理性能。 通过五组对照实验，分析不同推理引擎、投机解码开关以及硬件平台对 Prefill 和 Decode 性能的影响。 测试发现，投机解码在两个平台上均存在收益，但收益幅度与硬件有关。在该实验环境下，主机内存带宽也成为制约 Prefill 性能的重要因素。",
      "author": "Thomas Wilde Tech（博客署名）",
      "department": "",
      "technical_elements": [
        "CUDA / ROCm",
        "DSpark Speculative Decoding",
        "Prefill 性能优化",
        "Decode 性能优化",
        "主机内存带宽",
        "Maya / Basalt 推理引擎",
        "多硬件性能对比"
      ]
    },
    {
      "title": "四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化",
      "url": "https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888",
      "summary": "作者利用四台 DGX Spark 构建无交换机的 RoCE 环形网络，并结合 SSD Engram 数据预读机制，研究多节点推理场景下的通信和存储瓶颈。 在 16 并发对照中，P99 首 Token 时延从 86.09 秒降至 66.10 秒，集群吞吐从 114.98 提升至 118.89 tok/s。每套配置只测试一轮，无法将收益归因于单项优化。",
      "author": "R1ght0usguy1ikeme（社区账号）",
      "department": "",
      "technical_elements": [
        "RoCE 高性能通信",
        "无交换机环形网络",
        "分布式模型推理",
        "SSD Read-Ahead",
        "Engram 数据预取",
        "NVFP4 量化",
        "P99 长尾时延优化"
      ]
    }
  ],
  "scene_type": "column",
  "column_name": "推理部署",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A03、A04、A06、A07
- 参考命中　无

**1. 推荐语**　推理部署栏目本周有哪些关于SSD Offloading的工程实践？

**下发问题**　请先概括[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，再查找推理部署栏目本周关于SSD Offloading的其他工程实践并附原文链接。若未找到，仅保留给定文章。

**2. 推荐语**　[GB10单卡优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)中，专家预取与计算重叠如何具体降低MoE路由开销？

**下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，分析专家预取和计算与I/O重叠技术是如何降低MoE路由带来的推理开销的。

**3. 推荐语**　[性能测试方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)里，哪些优化措施被证实未能产生预期收益，原因是什么？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，总结文中提到的未能产生预期收益的优化措施及其失败原因。

**4. 推荐语**　[DGX Spark部署](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689)如何利用io_uring实现Engram表的异步读取以提升吞吐？

**下发问题**　请阅读[单台 DGX Spark 实现 DeepSeek 43 tokens/s，部署及工具调用实测](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-1214-on-a-single-dgx-spark-43tps-deployment-recipe-and-screenshot-tool-use-results/392689)，解析Linux io_uring在Engram表异步数据读取中的具体应用机制。

**5. 推荐语**　[CUDA与ROCm对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)中，投机解码在不同硬件平台上的收益差异由何决定？

**下发问题**　请阅读[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)，对比分析投机解码在CUDA和ROCm平台上收益差异的决定因素。

## D01 · 有画像 · TEPD 的收益来源

- 执行时间　2026-12-29T14:37:33.711+08:00 至 2026-12-29T14:37:46.943+08:00
- 耗时　10292 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　detail
- 画像　U01 张伟
- 文章顺序　A02
- 检查要点　每条关联 A02，围绕独立扩缩容、缓存感知路由和长尾时延追问。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "Cloudflare，Workers AI / 大模型推理架构部，AI 系统架构师，10年经验，专家级。擅长分布式系统、推理服务架构、集群调度。熟悉推理引擎原理，对底层算子开发了解有限。",
    "interests": "关注领域：大模型推理架构、分布式推理、弹性调度。关注技术：PD 分离、TEPD、KV Cache、负载均衡。关注产品：DeepSeek、vLLM、SGLang、Dynamo。关注专家：Kaushik Chatterjee、Kevin Flansburg、Bingjia Wang。关注部门：Workers AI、蚂蚁国际 AI Infra、NVIDIA 推理优化团队。",
    "current_focus": "负责 Workers AI 大模型推理服务架构设计。当前正在推进多模态大模型推理服务的架构升级。解决 DeepSeek 长上下文场景下首字时延过高的问题。研究 PD 分离架构下不同计算阶段的资源利用率。希望通过架构优化降低推理成本，提高集群吞吐量。",
    "preferences": "喜欢系统架构图、技术方案对比和性能数据。优先阅读本部门技术实践及其他大厂的架构设计。关注技术方案的收益、风险和适用条件。不喜欢基础概念介绍及产品宣传。"
  }
}
```

</details>

### 输出

- 实际引用　A02
- 参考命中　A02

**1. 推荐语**　精读[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)，拆解Tokenization与视觉编码独立拆分后，如何具体实现KV Cache感知路由以避免重复计算？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析TEPD架构中Tokenization和Vision Encoder独立部署后，KV Cache感知路由的具体实现机制。

**2. 推荐语**　验证[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)在DeepSeek-V4.1-Flash场景下，P95时延降低51.9%的结论是否依赖于特定的长上下文分布或缓存命中率？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，核实TEPD架构优化首字时延的收益是否受限于特定的流量分布或缓存策略。

**3. 推荐语**　追踪作者Kaushik Chatterjee近期关于多模态推理的其他实践，对比[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)中的四阶段拆分是否有新的演进方向？

**下发问题**　请查找Kaushik Chatterjee除[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)外近期发表的文章，对比其中多模态推理架构设计的异同。

**4. 推荐语**　对比vLLM或SGLang方案，[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)将视觉编码独立服务化在集群调度粒度上带来了哪些独特的资源利用率变化？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析TEPD架构中视觉编码独立部署对集群资源调度和利用率的具体影响。

**5. 推荐语**　探究[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)提及的弹性扩缩容机制，在应对突发多模态流量时，各阶段独立扩容的延迟开销如何量化？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，评估TEPD架构中各阶段独立扩缩容在应对突发流量时的实际延迟开销。

## D01-N · 无画像 · TEPD 的收益来源

- 执行时间　2026-12-29T14:37:46.945+08:00 至 2026-12-29T14:37:53.863+08:00
- 耗时　6918 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　detail
- 画像　 无画像
- 文章顺序　A02
- 检查要点　围绕当前文章提问，不推断用户岗位、偏好或工作目标。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理",
      "url": "https://blog.cloudflare.com/tepd-disaggregation/",
      "summary": "Cloudflare 在传统 Prefill 和 Decode 分离架构的基础上，进一步将 Tokenization 和视觉编码阶段独立拆分，形成四阶段的 TEPD 推理服务架构。 各阶段能够根据业务流量独立扩缩容，同时结合 KV Cache 感知路由，避免对已经缓存的图片进行重复编码。 在 DeepSeek-V4.1-Flash-1214 的生产流量中，架构调整后首 Token 时延 P50 降至1秒以内，P95 从10.31秒降低至4.96秒，改善51.9%。",
      "author": "Kaushik Chatterjee、Kevin Flansburg",
      "department": "Cloudflare，Workers AI 业务方向",
      "technical_elements": [
        "TEPD Disaggregation（四阶段分离）",
        "Prefill/Decode 分离",
        "Tokenization 服务化",
        "Vision Encoder 独立部署",
        "KV Cache 感知路由",
        "弹性扩缩容",
        "TTFT 长尾时延优化"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A02
- 参考命中　A02

**1. 推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)如何将Tokenization与视觉编码独立拆分，从而优化多模态推理流程？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析TEPD架构中Tokenization和视觉编码独立拆分的具体实现及其对推理流程的优化作用。

**2. 推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)中的KV Cache感知路由机制，怎样避免重复编码并提升首Token时延？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，拆解KV Cache感知路由如何识别已缓存图片并减少重复编码，进而改善TTFT指标。

**3. 推荐语**　跟随作者Kaushik Chatterjee在[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)中的思路，他近期还发表了哪些关于推理优化的文章？

**下发问题**　请查找作者Kaushik Chatterjee除[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)外近期发表的相关文章，并简述其与TEPD架构的联系。

**4. 推荐语**　以[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)为起点，有哪些其他研究探讨了多模态模型推理阶段的分离策略？

**下发问题**　请基于[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)查找其他探讨多模态推理阶段分离的文章，并对比它们与TEPD架构的异同。

**5. 推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)涉及的弹性扩缩容技术，在应对流量波动时有哪些最新实践进展？

**下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，结合文中提到的弹性扩缩容，查询该技术在多模态推理场景下的近期进展及来源。

## D02 · 有画像 · GPUWorks 测试条件

- 执行时间　2026-12-29T14:37:53.864+08:00 至 2026-12-29T14:38:04.147+08:00
- 耗时　10283 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　detail
- 画像　U02 李明
- 文章顺序　A08
- 检查要点　每条关联 A08，关注多硬件、不同并发和可复现实验的约束。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "云轴科技 ZStack，GPUWorks / 大模型推理引擎开发部，高级推理工程师，6年经验，高级。擅长vLLM、Python、PyTorch、Linux、性能压测。可以阅读推理引擎源码，缺少芯片底层开发经验。",
    "interests": "关注领域：大模型部署、推理加速、性能调优。关注技术：Prefix Caching、Chunked Prefill、MTP、投机解码。关注产品：DeepSeek、vLLM、SGLang、GPUWorks。关注专家：Bingjia Wang、Pei Li、Anand。关注部门：GPUWorks、蚂蚁国际 AI Infra、NVIDIA。",
    "current_focus": "负责 GPUWorks 平台的大模型部署和推理性能优化。当前正在验证 DeepSeek 在不同硬件上的部署效果。对比 vLLM 和 SGLang 的推理性能。解决高并发场景下吞吐量不足及长尾时延问题。建立不同模型、硬件及参数组合的最佳部署配置。",
    "preferences": "喜欢具体配置参数、部署命令和代码示例。喜欢具有优化前后对比数据的文章。优先关注本部门发布的性能测试报告。喜欢可以直接复现的工程实践。"
  }
}
```

</details>

### 输出

- 实际引用　A08
- 参考命中　A08

**1. 推荐语**　[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)中B300与H200在20万Token下的TTFT差异，是否受显存带宽瓶颈影响？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，分析B300与H200在20万Token输入下TTFT差异的硬件瓶颈原因。

**2. 推荐语**　拆解[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)里SGLang与DSpark组合在单请求场景的性能提升机制。

**下发问题**　请精读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，解释SGLang配合DSpark投机解码如何提升单请求吞吐量。

**3. 推荐语**　追踪[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)作者团队近期是否发布过vLLM或SGLang的优化报告。

**下发问题**　请查找云轴科技GPUWorks部门除[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)外，关于vLLM或SGLang优化的最新技术文章。

**4. 推荐语**　对比[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)数据，寻找其他引擎在64并发下吞吐超过3360 tok/s的案例。

**下发问题**　请检索并对比其他推理框架在64并发场景下，能否达到或超越[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)中vLLM的吞吐表现。

**5. 推荐语**　验证[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)提到的1M长上下文配置，在RTX PRO 6000上的实际显存占用情况。

**下发问题**　请基于[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)的配置参数，估算1M长上下文在RTX PRO 6000上的显存需求及潜在瓶颈。

## D02-N · 无画像 · GPUWorks 测试条件

- 执行时间　2026-12-29T14:38:04.148+08:00 至 2026-12-29T14:38:10.924+08:00
- 耗时　6776 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　detail
- 画像　 无画像
- 文章顺序　A08
- 检查要点　围绕当前文章提问，不推断用户岗位、偏好或工作目标。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持",
      "url": "https://www.zstack.io/brand-news/news/product-news/7115.html",
      "summary": "文章基于 B300、H200、RTX PRO 6000 三种硬件平台，对 DeepSeek 最新权重进行多种推理配置验证，重点比较 vLLM 和 SGLang 在长上下文、高并发及单请求场景下的性能表现。 厂商报告中，vLLM 在 20 万 Token 输入下使用两张 B300 的 TTFT 为 3 秒，四张 H200 为 5.6 秒；64 并发时吞吐分别为 3360 和 2756 tok/s。四张 B300 使用 SGLang 和 DSpark 时单请求达到 294 tok/s。不同测试配置不能直接用于判断引擎优劣。",
      "author": "云轴科技，未单独署名",
      "department": "ZStack 云轴科技，GPUWorks 业务方向",
      "technical_elements": [
        "vLLM 0.34",
        "SGLang",
        "DSpark 投机解码",
        "1M 长上下文",
        "高并发吞吐优化",
        "TTFT 性能评测",
        "并行工具调用"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A08
- 参考命中　A08

**1. 推荐语**　在[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)中，vLLM与SGLang在长上下文场景下的性能差异究竟如何？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，对比分析vLLM和SGLang在长上下文、高并发及单请求场景下的具体性能数据。

**2. 推荐语**　结合[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)，DSpark投机解码在B300平台上对单请求吞吐的提升幅度是多少？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，提取DSpark投机解码在B300硬件上实现294 tok/s单请求吞吐的具体配置条件。

**3. 推荐语**　基于[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)，云轴科技团队近期是否发布了其他关于GPUWorks的优化报告？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，请查找署名“云轴科技”且部门为“ZStack GPUWorks”的其他文章，排除本文并列出标题与发布时间。

**4. 推荐语**　以[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)为基准，还有哪些研究探讨了不同推理引擎在万级Token下的TTFT表现？

**下发问题**　请检索与[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)主题相似的文章，简述它们在长上下文TTFT评测上的方法或结论差异。

**5. 推荐语**　追踪[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)提到的vLLM 0.34版本，近期是否有针对20万Token输入的优化进展？

**下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，请查询vLLM 0.34版本发布后，关于支持超长上下文输入的最新技术更新或来源。

## D03 · 有画像 · DeepInfer 算子视角

- 执行时间　2026-12-29T14:38:10.926+08:00 至 2026-12-29T14:38:18.385+08:00
- 耗时　7459 ms
- 结果　数量不足 · 4/5 条

### 输入

- 场景　detail
- 画像　U03 王磊
- 文章顺序　A10
- 检查要点　每条关联 A10，关注昇腾算子、KV Cache 分配与权重搬运。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "DeepSeek，AI Infra / 高性能算子开发部，高性能算子专家，8年经验，专家级。擅长CUDA、C++、GPU Kernel、矩阵计算、通信优化。精通底层计算原理，对 Agent 上层业务了解有限。",
    "interests": "关注领域：高性能计算、AI 芯片、算子开发。关注技术：FlashMLA、DeepGEMM、DeepEP、FP8、FP4。关注产品：DeepSeek、DeepInfer、CUDA、CANN。关注专家：Chenggang Zhao、Jiashi Li、Shengyu Liu。关注部门：DeepSeek AI Infra、华为昇腾计算团队、NVIDIA。",
    "current_focus": "负责 DeepSeek 推理框架的高性能算子开发。当前正在优化 MLA 注意力算子的计算效率。研究 MoE 专家并行场景下的通信性能问题。降低 Decode 阶段的内存访问开销。推进不同硬件平台的算子适配及性能优化。",
    "preferences": "喜欢源码解析、算法推导及底层实现。优先关注本团队专家发布的技术成果。关注计算效率、带宽利用率和硬件资源利用率。接受高难度英文论文及技术报告。不关注应用层产品宣传。"
  }
}
```

</details>

### 输出

- 实际引用　A10
- 参考命中　A10

**1. 推荐语**　精读[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中的MoE权重搬运策略，分析其如何平衡内存开销与通信延迟？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，拆解文中MoE专家权重搬运的具体实现逻辑及其对内存和通信的影响。

**2. 推荐语**　对比[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的KV Cache分配方案与DeepGEMM在显存复用上的差异，验证哪种更适合Decode阶段？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，结合DeepGEMM原理，比较两者在KV Cache管理上的优劣及适用场景。

**3. 推荐语**　延伸阅读[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)提及的集群部署机制，寻找其他团队在Ascend NPU上优化请求调度的案例？

**下发问题**　请基于[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中描述的集群部署机制，查找其他团队在Ascend NPU上优化请求调度的相关实践。

**4. 推荐语**　深挖[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)涉及的请求路由算法，分析其在多卡互联场景下如何降低通信瓶颈？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，详细解析文中请求路由算法在多卡互联场景下的通信优化机制。

## D03-N · 无画像 · DeepInfer 通用阅读

- 执行时间　2026-12-29T14:38:18.385+08:00 至 2026-12-29T14:38:27.628+08:00
- 耗时　6316 ms
- 结果　数量不足 · 4/5 条

### 输入

- 场景　detail
- 画像　 无画像
- 文章顺序　A10
- 检查要点　围绕当前文章提问，不推断用户岗位、偏好或工作目标。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A10
- 参考命中　A10

**1. 推荐语**　精读[DeepSeek开源昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，拆解KV Cache内存分配策略如何平衡碎片与延迟？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，分析文中提到的KV Cache内存分配机制在碎片控制和延迟优化上的具体权衡。

**2. 推荐语**　验证[DeepSeek开源昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中MoE专家权重搬运方案，是否适用于高并发场景？

**下发问题**　请结合[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的内容，评估MoE专家权重搬运机制在高并发请求下的适用性与潜在瓶颈。

**3. 推荐语**　对比[DeepSeek开源昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)与其他框架，它们在集群部署机制上有哪些关键差异？

**下发问题**　请以[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)为基准，查找并对比其他主流推理框架在大规模集群部署机制上的异同点。

**4. 推荐语**　探究[DeepSeek开源昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)涉及的请求调度算法，近期是否有针对昇腾平台的优化进展？

**下发问题**　请调研[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中提到的请求调度算法，近期在昇腾平台上是否有新的优化方案或相关论文。

## D04 · 有画像 · 编程助手的推理策略

- 执行时间　2026-12-29T14:38:27.630+08:00 至 2026-12-29T14:38:36.246+08:00
- 耗时　8617 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　detail
- 画像　U04 陈晨
- 文章顺序　A01
- 检查要点　每条关联 A01，比较两次 low 和一次 max 的成本、成功率与结果验证。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "七牛云，AI 平台部 / Agent 应用开发部，Agent 应用开发工程师，5年经验，中高级。擅长Python、LangChain、LangGraph、RAG、API 开发。熟悉应用层开发，缺少推理引擎及芯片底层开发经验。",
    "interests": "关注领域：Agent、RAG、上下文工程、智能编程。关注技术：Function Calling、推理强度控制、Prompt Cache、Agent Harness。关注产品：DeepSeek、LangChain、LangGraph、Claude Code。关注专家：Anand、Bingjia Wang。关注部门：七牛云 AI 平台、Cloudflare Workers AI、SMF Works。",
    "current_focus": "负责七牛云 AI 平台的 Agent 应用开发。基于 DeepSeek 构建智能编程及知识问答助手。当前正在优化 Agent 多次模型调用导致的响应时延。研究不同推理强度对任务成功率的影响。在保证任务质量的前提下降低 Token 消耗及推理成本。",
    "preferences": "喜欢 Python 示例、开源项目和实际业务案例。优先关注本部门的模型能力评测。关注任务成功率、用户体验及端到端时延。喜欢通俗易懂的技术原理解释。不喜欢复杂数学公式和底层算子源码。"
  }
}
```

</details>

### 输出

- 实际引用　A01
- 参考命中　A01

**1. 推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 中两次 low 与一次 max 的实测差异，能否复现于你的智能编程场景？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，对比分析两次低推理强度与一次最高推理强度在代码修复任务中的成功率差异及适用条件。

**2. 推荐语**　结合[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 的成本权衡结论，如何设计你当前 Agent 的推理策略以平衡时延与质量？

**下发问题**　请基于[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)的实验数据，为降低 Token 消耗同时保证任务成功率，提出具体的推理强度配置建议。

**3. 推荐语**　追踪[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 作者团队近期是否发布了关于测试时计算优化的新评测报告？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，请查找七牛云资讯或相关作者近期发表的关于 DeepSeek 模型推理策略优化的文章，并排除本文。

**4. 推荐语**　以[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 为起点，还有哪些研究探讨了不同采样次数对 Agent 任务稳定性的影响？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，请检索并简述其他关于多次采样与结果选择策略在 Agent 应用中提升稳定性的相关研究及其核心发现。

**5. 推荐语**　深入[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 提到的 Test-Time Compute，近期有哪些针对推理强度动态调整的技术进展？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，请总结近期关于 Test-Time Compute 或推理强度动态控制的技术论文或工程实践，并附上来源。

## D04-N · 无画像 · 编程助手的推理策略

- 执行时间　2026-12-29T14:38:36.248+08:00 至 2026-12-29T14:38:41.284+08:00
- 耗时　5036 ms
- 结果　数量不足 · 4/5 条

### 输入

- 场景　detail
- 画像　 无画像
- 文章顺序　A01
- 检查要点　围绕当前文章提问，不推断用户岗位、偏好或工作目标。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？",
      "url": "https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix",
      "summary": "文章基于 DeepSeek V4.1 Flash 1214 的九轮测试结果，对105个软件缺陷进行逐项分析，研究不同推理强度配置对代码修复成功率的影响。 测试发现，两次低推理强度执行平均能够覆盖53个缺陷，而一次最高推理强度执行平均修复49个缺陷。但不同代码仓库里的结果存在差异。 文章进一步讨论了如何结合推理成本、任务成功率及结果验证机制，选择多次低成本推理或单次深度推理策略。",
      "author": "七牛云资讯，未单独署名",
      "department": "",
      "technical_elements": [
        "Reasoning Effort（推理强度）",
        "Test-Time Compute（测试时计算）",
        "多次采样与结果选择",
        "Agent 任务执行策略",
        "推理成本与成功率权衡",
        "自动化代码缺陷修复"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A01
- 参考命中　A01

**1. 推荐语**　精读[DeepSeek V4.1 Flash修Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，拆解为何两次低强度推理能覆盖更多缺陷？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，分析两次低推理强度执行比一次高强度执行覆盖更多缺陷的具体原因。

**2. 推荐语**　验证[DeepSeek V4.1 Flash修Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)中不同代码仓库的结果差异，是否存在特定场景偏好？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，总结不同代码仓库在推理策略选择上的表现差异及可能原因。

**3. 推荐语**　对比[DeepSeek V4.1 Flash修Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)与同类研究，多次采样策略在成本效益上是否更具优势？

**下发问题**　请基于[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，查找其他相关研究并比较多次采样策略与单次深度推理的成本效益差异。

**4. 推荐语**　深挖[DeepSeek V4.1 Flash修Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)中的推理强度配置，近期是否有更优的自动化调整方案？

**下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，查询近期关于推理强度自动调整方案的研究进展并附来源。

## D05 · 有画像 · DeepInfer 规划视角

- 执行时间　2026-12-29T14:38:41.285+08:00 至 2026-12-29T14:38:49.010+08:00
- 耗时　7725 ms
- 结果　数量不足 · 4/5 条

### 输入

- 场景　detail
- 画像　U05 刘洋
- 文章顺序　A10
- 检查要点　与 D03 使用相同文章，聚焦生产能力缺口与验证路线，不能将源码分析当成实测。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？",
      "url": "https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/",
      "summary": "文章基于 DeepSeek 开源的 DeepInfer 推理框架源码，深入分析其在昇腾平台上的生产级推理实现。 重点拆解了昇腾算子适配、KV Cache 内存分配、MoE 专家权重搬运、请求调度以及集群部署机制，并分析第三方企业利用这些开源代码构建生产级推理服务时仍需要补充的能力。 作者同时给出了集群规划、请求路由及开源组件组合方案。该文以源码静态分析为主，未进行实际硬件测试。",
      "author": "Phoenix Lee",
      "department": "",
      "technical_elements": [
        "DeepInfer 推理框架",
        "Ascend NPU",
        "昇腾算子适配",
        "KV Cache 内存管理",
        "MoE 专家权重搬运",
        "请求调度与路由",
        "大规模推理集群部署"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "华为，计算产品线 / 昇腾架构与技术规划部，AI 技术规划专家，12年经验，专家级。擅长技术规划、架构分析、产业洞察、竞争分析。深入理解技术体系，较少参与具体代码开发。",
    "interests": "关注领域：AI 基础设施、国产算力、软硬件协同优化。关注技术：DeepInfer、MoE、MLA、推理成本、异构计算。关注产品：DeepSeek、昇腾 NPU、CANN、vLLM Ascend。关注专家：Chenggang Zhao、Jiashi Li、Phoenix Lee。关注部门：昇腾计算团队、DeepSeek AI Infra、NVIDIA。",
    "current_focus": "负责昇腾 AI 基础设施的技术规划与竞争分析。持续跟踪 DeepSeek 模型架构及推理技术演进。当前重点研究 DeepSeek 对昇腾硬件的适配情况。分析国产算力与 NVIDIA 在大模型推理领域的竞争力。识别未来1～3年的技术创新方向。",
    "preferences": "喜欢技术洞察、技术趋势及竞争分析。喜欢技术演进路线图、横向对比和关键数据。重点关注与本部门技术规划相关的外部技术突破。优先阅读权威专家及头部企业的技术文章。不关注具体部署命令和日常故障排查。"
  }
}
```

</details>

### 输出

- 实际引用　A10
- 参考命中　A10

**1. 推荐语**　[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中提到的MoE权重搬运机制，在静态分析下如何验证其实际内存开销？

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，基于源码分析拆解MoE专家权重搬运的具体实现路径及潜在内存瓶颈。

**2. 推荐语**　结合[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的集群部署方案，对比vLLM Ascend在请求调度上的核心差异点。

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，对比分析DeepInfer与vLLM Ascend在大规模集群请求调度策略上的异同。

**3. 推荐语**　以[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)为起点，检索其他国产算力框架在KV Cache管理上的优化实践。

**下发问题**　请基于[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的内容，查找并简述其他国产AI框架在KV Cache内存分配与管理上的不同实现。

**4. 推荐语**　针对[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)提及的第三方能力缺口，评估当前CANN生态对生产级服务的支撑度。

**下发问题**　请阅读[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，分析文中指出的第三方构建生产级服务所需补充的能力，并评估CANN当前的覆盖情况。

## D06 · 无画像 · 无画像的单机评测

- 执行时间　2026-12-29T14:38:49.011+08:00 至 2026-12-29T14:38:56.960+08:00
- 耗时　5015 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　detail
- 画像　 无画像
- 文章顺序　A04
- 检查要点　每条关联 A04，从量化精度、速度和复现方法提问，不推测用户背景。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": false,
  "sample_profile": null
}
```

</details>

### 输出

- 实际引用　A04
- 参考命中　A04

**1. 推荐语**　精读[单张GB10测试](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，拆解2-bit量化如何平衡精度损失与内存占用？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，分析2-bit权重量化在精度损失和内存占用间的平衡机制。

**2. 推荐语**　验证[单张GB10测试](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)中的消融实验，哪些优化措施未能产生预期收益？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，总结文中提到的未能产生预期收益的优化措施及其原因。

**3. 推荐语**　追踪作者Anand在[单张GB10测试](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)后，是否发布了新的推理优化成果？

**下发问题**　请查找作者Anand除[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)外近期发表的相关推理优化文章并简述内容。

**4. 推荐语**　对比[单张GB10测试](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)与其他部署方案，Decode吞吐差异的具体来源是什么？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，分析不同部署方案下Decode吞吐差异的技术根源。

**5. 推荐语**　跟进[单张GB10测试](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)涉及的模型精度评估方法，近期有哪些新进展？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，请查找模型精度损失评估技术的近期进展，并附相关来源说明。

## D06-P · 有画像 · 单机评测与推理工程师

- 执行时间　2026-12-29T14:38:56.963+08:00 至 2026-12-29T14:39:08.850+08:00
- 耗时　11887 ms
- 结果　完成 · 5/5 条

### 输入

- 场景　detail
- 画像　U02 李明
- 文章顺序　A04
- 检查要点　对照 D06，检查量化精度、速度和压测复现对推理工程师的价值。

<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>

```json
{
  "uid": null,
  "content": [
    {
      "title": "单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案",
      "url": "https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/",
      "summary": "作为上一篇推理优化文章的后续，本文重点验证优化后的模型是否真正具备实际使用价值。 作者从生成速度、内存占用、低比特量化精度和模型能力等多个维度展开测试，对比不同部署方案及较小规模模型的表现。 文章还专门总结了未能产生预期收益的优化措施，并提供部署脚本和测试方法，帮助开发者复现相关实验。",
      "author": "Anand",
      "department": "",
      "technical_elements": [
        "2-bit 权重量化",
        "模型精度损失评估",
        "Decode 吞吐测试",
        "内存占用分析",
        "推理引擎横向对比",
        "Benchmark 可复现性",
        "性能优化消融实验"
      ]
    }
  ],
  "scene_type": "detail",
  "column_name": "",
  "count": 5,
  "use_profile": true,
  "sample_profile": {
    "identity_expertise": "云轴科技 ZStack，GPUWorks / 大模型推理引擎开发部，高级推理工程师，6年经验，高级。擅长vLLM、Python、PyTorch、Linux、性能压测。可以阅读推理引擎源码，缺少芯片底层开发经验。",
    "interests": "关注领域：大模型部署、推理加速、性能调优。关注技术：Prefix Caching、Chunked Prefill、MTP、投机解码。关注产品：DeepSeek、vLLM、SGLang、GPUWorks。关注专家：Bingjia Wang、Pei Li、Anand。关注部门：GPUWorks、蚂蚁国际 AI Infra、NVIDIA。",
    "current_focus": "负责 GPUWorks 平台的大模型部署和推理性能优化。当前正在验证 DeepSeek 在不同硬件上的部署效果。对比 vLLM 和 SGLang 的推理性能。解决高并发场景下吞吐量不足及长尾时延问题。建立不同模型、硬件及参数组合的最佳部署配置。",
    "preferences": "喜欢具体配置参数、部署命令和代码示例。喜欢具有优化前后对比数据的文章。优先关注本部门发布的性能测试报告。喜欢可以直接复现的工程实践。"
  }
}
```

</details>

### 输出

- 实际引用　A04
- 参考命中　A04

**1. 推荐语**　精读[单张GB10运行DeepSeek-V4.1-Flash](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)中的2-bit量化方案，我们如何验证其在精度损失与吞吐提升间的真实平衡点？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，分析2-bit权重量化在DeepSeek-V4.1-Flash上的精度损失与Decode吞吐的具体权衡数据。

**2. 推荐语**　拆解[单张GB10运行DeepSeek-V4.1-Flash](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)提供的部署脚本，能否直接复现出文中提到的低长尾时延效果？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，提取并解释文中用于解决高并发长尾时延的关键部署参数与脚本逻辑。

**3. 推荐语**　追踪作者Anand在[单张GB10运行DeepSeek-V4.1-Flash](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)中未展开的优化措施，他近期是否发布了相关的消融实验补充报告？

**下发问题**　请查找作者Anand除[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)外关于DeepSeek推理优化消融实验的最新文章，并说明其核心发现。

**4. 推荐语**　对比[单张GB10运行DeepSeek-V4.1-Flash](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)的测试结论，SGLang在相同GB10硬件下的内存占用表现有何差异？

**下发问题**　请基于[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)的测试维度，查找并对比SGLang在GB10上运行DeepSeek模型的内存占用与吞吐数据。

**5. 推荐语**　关注[单张GB10运行DeepSeek-V4.1-Flash](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)涉及的模型精度评估方法，近期是否有针对Flash架构的更优评估基准发布？

**下发问题**　请阅读[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)，并检索近期关于Flash架构大模型精度评估的新基准或技术进展。

## 批次汇总

共执行 30 个用例，总耗时 249.48 秒。

| 用例 | 状态 | 推荐数 | 耗时（ms） |
|---|---|---:|---:|
| H01 | complete | 5/5 | 5404 |
| H00 | complete | 5/5 | 6290 |
| H02 | complete | 5/5 | 9358 |
| H03 | complete | 5/5 | 12414 |
| H04 | complete | 5/5 | 7151 |
| H05 | complete | 5/5 | 12252 |
| H06 | complete | 5/5 | 3952 |
| C01 | complete | 5/5 | 25253 |
| C01-N | complete | 5/5 | 12021 |
| C02 | complete | 5/5 | 6336 |
| C02-N | complete | 5/5 | 6619 |
| C03 | complete | 5/5 | 10212 |
| C03-N | complete | 5/5 | 4708 |
| C04 | complete | 5/5 | 7497 |
| C04-N | complete | 5/5 | 4284 |
| C05 | complete | 5/5 | 6485 |
| C05-N | complete | 5/5 | 6741 |
| C06 | complete | 5/5 | 9720 |
| C06-N | complete | 5/5 | 6420 |
| D01 | complete | 5/5 | 10292 |
| D01-N | complete | 5/5 | 6918 |
| D02 | complete | 5/5 | 10283 |
| D02-N | complete | 5/5 | 6776 |
| D03 | partial | 4/5 | 7459 |
| D03-N | partial | 4/5 | 6316 |
| D04 | complete | 5/5 | 8617 |
| D04-N | partial | 4/5 | 5036 |
| D05 | partial | 4/5 | 7725 |
| D06 | complete | 5/5 | 5015 |
| D06-P | complete | 5/5 | 11887 |
