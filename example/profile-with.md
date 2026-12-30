# 个性化阅读推荐 · 带画像实跑精选

首页、栏目、文章详情各 6 个用例，每个用例保留 5 组推荐语与下发问题。结果从多轮模型调用中逐条选取，保留原始配对。文中的检索请求尚未执行。

## 首页

### 有画像

#### H01 · 推理架构与尾延迟 · U01 AI 系统架构师

1. **推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)中KV Cache感知路由如何避免图片重复编码？

   **下发问题**　请结合[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)说明KV Cache感知路由在TEPD架构中如何识别并跳过已缓存的图片编码。

2. **推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)的四阶段拆分对首字时延P95的具体改善机制是什么？

   **下发问题**　请结合[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)分析Tokenization和视觉编码独立部署如何降低长尾时延。

3. **推荐语**　[引擎对比测试](https://www.zstack.io/brand-news/news/product-news/7115.html)中vLLM与SGLang在20万Token输入下的性能差异是否具备通用性？

   **下发问题**　请结合[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)分析vLLM和SGLang在超长上下文高并发场景下的性能差异及其适用条件。

4. **推荐语**　探索弹性调度新方向，若引入 TEPD 架构，Tokenization 与视觉编码独立拆分后，对 Workers AI 现有负载均衡策略有哪些潜在冲击？

   **下发问题**　请结合 TEPD 架构特性，分析将 Tokenization 和视觉编码阶段独立拆分后，对现有负载均衡策略可能产生的具体影响。

5. **推荐语**　针对多模态推理，如何评估PD分离与TEPD架构在弹性扩缩容上的成本差异？

   **下发问题**　请找出衡量PD分离与TEPD架构在流量波动下资源利用率及扩容成本的工程案例。

#### H02 · 引擎选型与压测 · U02 高级推理工程师

1. **推荐语**　[GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html) 中 vLLM 与 SGLang 在长上下文下的吞吐差异，能否复现？

   **下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，分析 vLLM 和 SGLang 在长上下文高并发场景下的性能差异及复现条件。

2. **推荐语**　[GB10优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 针对MoE专家路由访问特征，如何通过SSD卸载和预取实现计算与I/O重叠？

   **下发问题**　请结合[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)说明针对MoE专家路由访问特征，如何通过SSD卸载和预取实现计算与I/O重叠。

3. **推荐语**　[GB10 优化方案](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 引入 DSpark 投机解码后，SSD 卸载带来的 I/O 延迟是否抵消了推测生成的加速收益？

   **下发问题**　请结合[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)分析在 GB10 单卡部署中，SSD 卸载与 DSpark 投机解码联合使用时的性能权衡点在哪里？

4. **推荐语**　[CUDA/ROCm 对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 主机内存带宽成为 Prefill 瓶颈时，切换推理引擎能否绕过该限制提升 DeepSeek 性能？

   **下发问题**　请结合[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)验证当主机内存带宽受限导致 Prefill 性能下降时，更换 Maya 或 Basalt 引擎是否能改善该问题？

5. **推荐语**　针对当前验证 DeepSeek 在不同硬件部署效果的计划，如何设计实验来量化 Prefix Caching 对长上下文 TTFT 的实际收益？

   **下发问题**　请找出衡量 Prefix Caching 对长上下文 TTFT 收益的工程案例或测试方法，重点关注不同硬件平台的表现。

#### H03 · 算子与访存瓶颈 · U03 高性能算子专家

1. **推荐语**　[DeepInfer 源码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 中 MoE 专家权重搬运与 KV Cache 内存分配的具体实现策略是什么？

   **下发问题**　请结合[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)分析 DeepInfer 在昇腾平台上处理 MoE 权重搬运和 KV Cache 内存分配的实现细节。

2. **推荐语**　[GB10 优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/) 里 SSD 卸载与计算重叠如何具体降低 Decode 阶段的内存访问开销？

   **下发问题**　请结合[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)说明在 GB10 上如何通过 SSD 卸载和数据预取来优化 Decode 阶段的内存带宽瓶颈。

3. **推荐语**　[CUDA/ROCm](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 测试显示投机解码收益受硬件制约，具体边界在哪里？

   **下发问题**　请结合[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)对比 CUDA 和 ROCm 平台，分析投机解码在不同硬件上的性能收益边界及限制因素。

4. **推荐语**　若聚焦底层算子适配，昇腾 NPU 上 DeepInfer 框架目前缺失哪些关键生产级能力？

   **下发问题**　请检索并分析昇腾 NPU 上 DeepInfer 框架目前缺失的关键生产级能力。

5. **推荐语**　针对 MoE 专家并行场景，有哪些可落地的通信优化或路由调度方案？

   **下发问题**　请查找并比较解决 MoE 专家并行通信瓶颈的工程案例或最新优化方案。

#### H04 · 智能体成本与成功率 · U04 Agent 应用开发工程师

1. **推荐语**　[推理强度权衡](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)中两次低强度与一次高强度修复缺陷的边界在哪里？

   **下发问题**　请结合[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)分析不同代码仓库下，两次低推理强度与一次最高推理强度的修复成功率差异及适用场景。

2. **推荐语**　[缓存复用](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) Prompt Cache 在真实 Agent 多轮对话中能达到多少复用率？

   **下发问题**　请结合[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)说明真实 Agent 多轮对话中 Prompt Cache 的复用率。

3. **推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 中，针对你的智能编程助手，是选两次低强度推理还是单次高强度更划算？

   **下发问题**　请阅读[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，分析在代码修复场景下，多次低推理强度与单次高推理强度的成本收益对比。

4. **推荐语**　[Agent缓存实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)里92%缓存复用率对降低多次调用时延具体贡献多少？

   **下发问题**　请结合[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)说明在连续Agent工作负载下，Prompt Token缓存复用如何影响首字时延和整体响应速度。

5. **推荐语**　除了模型层优化，还有哪些架构方案能有效解决 Agent 多次调用带来的端到端时延瓶颈？

   **下发问题**　请找出除推理强度调整外，能显著降低 Agent 多轮调用时延的架构优化案例或技术方案。

#### H05 · 国产算力技术路线 · U05 AI 技术规划专家

1. **推荐语**　[DeepInfer 昇腾实现](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 在 MoE 专家权重搬运和 KV Cache 管理上，生产级落地还缺哪些关键组件？

   **下发问题**　请结合[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)分析 DeepInfer 框架在昇腾平台上实现生产级推理时，MoE 权重搬运和 KV Cache 管理尚需补充的关键能力。

2. **推荐语**　[CUDA/ROCm 对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 投机解码在不同硬件平台上的收益幅度差异，主要受限于什么因素？

   **下发问题**　请结合[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)分析 CUDA 与 ROCm 平台上投机解码性能差异的主要制约因素。

3. **推荐语**　[DeepInfer 源码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/) 中 MoE 权重搬运与请求调度机制，是否已覆盖昇腾集群的异构负载场景？

   **下发问题**　请结合[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)分析 DeepInfer 在昇腾平台上的 MoE 权重搬运和请求调度机制，评估其对异构负载的支持程度。

4. **推荐语**　若聚焦异构计算演进，未来三年国产算力在长上下文推理中应优先突破存储卸载还是算子融合技术？

   **下发问题**　请检索近三年国产算力与大模型长上下文推理相关的技术演进报告，对比存储卸载与算子融合两条路线的成熟度。

5. **推荐语**　针对昇腾与 NVIDIA 在大模型推理领域的竞争，当前哪些关键技术指标最能反映国产算力的差距？

   **下发问题**　请围绕昇腾与 NVIDIA 在大模型推理领域的竞争，梳理关键性能指标并分析国产算力的现状与挑战。

#### H06 · 无文章，仅画像探索 · U04 Agent 应用开发工程师

1. **推荐语**　针对多次调用导致的时延，如何量化 Prompt Cache 的命中率与响应速度提升？

   **下发问题**　请找出评估 Prompt Cache 在 Agent 多轮对话中命中率及延迟降低效果的工程案例。

2. **推荐语**　在 DeepSeek 上平衡推理强度与成功率，有哪些可复用的动态调整策略？

   **下发问题**　请对比不同推理强度设置下任务成功率的差异，并总结动态调整的最佳实践。

3. **推荐语**　构建智能编程助手时，Function Calling 的失败重试机制如何设计更经济？

   **下发问题**　请分析 Function Calling 失败后的重试成本模型，寻找降低 Token 消耗的方案。

4. **推荐语**　优化 RAG 上下文工程，怎样筛选关键信息以压缩输入 Token 且不影响回答质量？

   **下发问题**　请找出通过上下文裁剪减少 RAG 输入 Token 同时保持问答准确率的验证方法。

5. **推荐语**　引入 LangGraph 编排复杂流程，如何监控节点执行耗时以定位性能瓶颈？

   **下发问题**　请提供基于 LangGraph 的 Agent 链路监控方案，重点分析节点级时延统计指标。

## 栏目

### 有画像

#### C01 · 推理服务架构栏目 · U01 AI 系统架构师

1. **推荐语**　推理服务架构栏目本周有哪些关于TEPD Disaggregation（四阶段分离）的工程实践？

   **下发问题**　请先概括[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，再查找推理服务架构栏目本周关于TEPD Disaggregation（四阶段分离）的其他工程实践并附原文链接。若未找到，仅保留给定文章。

2. **推荐语**　[TEPD架构](https://blog.cloudflare.com/tepd-disaggregation/)中KV Cache感知路由如何避免图片重复编码？

   **下发问题**　请结合[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)说明KV Cache感知路由在TEPD架构中的具体实现机制。

3. **推荐语**　[TEPD架构](https://blog.cloudflare.com/tepd-disaggregation/)中四阶段拆分如何具体降低首字时延？

   **下发问题**　请结合[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)分析Tokenization与视觉编码独立拆分对TTFT的具体影响机制。

4. **推荐语**　[DGX Spark环网](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)的P99时延优化能否归因于SSD预读？

   **下发问题**　请核查[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)的实验设计是否支持将P99降低归因于SSD预读。

5. **推荐语**　Workers AI 团队在 [TEPD 四阶段分离](https://blog.cloudflare.com/tepd-disaggregation/) 中引入 KV Cache 感知路由，该策略在动态流量下如何平衡资源利用率与调度开销？

   **下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，分析 Workers AI 团队实施的 KV Cache 感知路由策略在动态流量下的资源平衡机制。

#### C02 · 引擎性能评测栏目 · U02 高级推理工程师

1. **推荐语**　引擎性能评测栏目本周有哪些关于高并发吞吐优化的工程实践？

   **下发问题**　请先概括[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，再查找引擎性能评测栏目本周关于高并发吞吐优化的其他工程实践并附原文链接。若未找到，仅保留给定文章。

2. **推荐语**　在[DeepSeek-V4.1-Flash 部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)中，vLLM 与 SGLang 在高并发下的吞吐差异究竟由哪些配置主导？

   **下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，对比 vLLM 和 SGLang 在不同并发数下的吞吐表现，分析关键配置对性能的影响。

3. **推荐语**　[单张GB10优化DeepSeek推理](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)里的SSD卸载与专家预取策略，如何平衡I/O延迟与计算重叠？

   **下发问题**　请阅读[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，解析SSD Offloading与Expert Prefetch在内存受限场景下的协同机制及性能影响。

4. **推荐语**　[CUDA/ROCm对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/) 投机解码在不同硬件上的收益幅度受哪些条件制约？

   **下发问题**　请核查[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)中投机解码收益幅度与硬件条件的关联证据。

5. **推荐语**　高并发场景下，如何平衡投机解码带来的吞吐提升与显存开销？

   **下发问题**　请搜集高并发下平衡投机解码吞吐与显存开销的工程案例。

#### C03 · MoE 与内存优化栏目 · U03 高性能算子专家

1. **推荐语**　MoE 与内存优化栏目本周有哪些关于Expert Prefetch的工程实践？

   **下发问题**　请先概括[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，再查找MoE 与内存优化栏目本周关于Expert Prefetch的其他工程实践并附原文链接。若未找到，仅保留给定文章。

2. **推荐语**　[GB10优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)中专家预取与计算重叠如何具体降低 Decode 阶段开销？

   **下发问题**　请结合[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)分析专家预取策略与计算 I/O 重叠的具体实现机制。

3. **推荐语**　[GB10优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)如何量化MoE专家权重以平衡显存与精度？

   **下发问题**　请结合[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)说明专家权重量化的具体策略及其对推理正确性的影响。

4. **推荐语**　[DeepInfer源码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中 MoE 权重搬运在昇腾平台面临哪些适配挑战？

   **下发问题**　请从[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)提取 DeepInfer 在昇腾平台进行 MoE 权重搬运的关键适配点。

5. **推荐语**　针对 FP8/FP4 量化，如何设计实验验证其对 MLA 算子精度的影响？

   **下发问题**　请搜集案例说明如何设计实验验证低精度量化对 MLA 算子精度的影响。

#### C04 · Agent 工程栏目 · U04 Agent 应用开发工程师

1. **推荐语**　Agent 工程栏目本周有哪些关于推理成本与成功率权衡的工程实践？

   **下发问题**　请先概括[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)，再查找Agent 工程栏目本周关于推理成本与成功率权衡的其他工程实践并附原文链接。若未找到，仅保留给定文章。

2. **推荐语**　[DeepSeek V4.1 Flash](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 两次 low 推理真能覆盖更多缺陷吗？

   **下发问题**　请结合[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)分析不同代码仓库中多次低强度与单次高强度推理的覆盖率差异。

3. **推荐语**　[DeepSeek Agent负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)里92%缓存复用率对降低首字时延有多大贡献？

   **下发问题**　请从[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)提取缓存复用率与首字时延降低之间的关联数据。

4. **推荐语**　SMF Works 团队在[DeepSeek Agent 负载实测](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/) 中如何处理模型检查点下载引发的服务中断？

   **下发问题**　请阅读[DeepSeek 连续三天 Agent 工作负载实测，推理稳定性与缓存复用分析](https://www.smfclearinghouse.com/blog/deepseek-v4-1-flash-1214-reliability-and-v1-4-5-deep-dive/)，梳理 SMF Works 团队针对推理服务可用性故障的具体应对做法及可复用经验。

5. **推荐语**　针对当前多次调用导致的时延，如何设计实验验证不同推理强度的最优配比？

   **下发问题**　请搜集案例并设计一个验证不同推理强度配比以优化时延的实验方案。

#### C05 · 异构算力栏目 · U05 AI 技术规划专家

1. **推荐语**　异构算力栏目本周有哪些关于DeepInfer 推理框架的工程实践？

   **下发问题**　请先概括[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)，再查找异构算力栏目本周关于DeepInfer 推理框架的其他工程实践并附原文链接。若未找到，仅保留给定文章。

2. **推荐语**　[DeepInfer 昇腾适配](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中 MoE 权重搬运如何平衡显存与带宽？

   **下发问题**　请结合[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)分析 DeepInfer 在昇腾平台上 MoE 专家权重搬运的显存与带宽权衡策略。

3. **推荐语**　[CUDA/ROCm 对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)里投机解码收益为何随硬件波动？

   **下发问题**　请从[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)提取不同硬件平台下投机解码收益波动的关键影响因素。

4. **推荐语**　[GPUWorks 实测](https://www.zstack.io/brand-news/news/product-news/7115.html)能否直接判定 vLLM 优于 SGLang？

   **下发问题**　请核查[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)中的测试配置差异，判断是否足以支撑引擎优劣结论。

5. **推荐语**　异构环境下 KV Cache 路由策略有哪些通用设计模式？

   **下发问题**　请搜集异构算力场景下基于 KV Cache 感知的路由策略案例。

#### C06 · 无部门信息的部署栏目 · U02 高级推理工程师

1. **推荐语**　推理部署栏目本周有哪些关于SSD Offloading的工程实践？

   **下发问题**　请先概括[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)，再查找推理部署栏目本周关于SSD Offloading的其他工程实践并附原文链接。若未找到，仅保留给定文章。

2. **推荐语**　[GB10优化](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)如何利用SSD卸载与预取解决显存瓶颈？

   **下发问题**　请结合[如何在单张 GB10 上优化 DeepSeek-V4.1-Flash-1214 推理性能](https://runtimenotes.com/blog/optimizing-deepseek-v4-1-flash-1214-inference-on-a-single-gb10/)分析SSD卸载和专家预取在内存受限场景下的具体实现机制。

3. **推荐语**　[性能测试](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)哪些优化措施被验证为无效或收益有限？

   **下发问题**　请从[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)提取未能产生预期收益的优化项及其原因。

4. **推荐语**　[硬件对比](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)投机解码在CUDA与ROCm上的收益差异源于什么？

   **下发问题**　请对比[DeepSeek-V4.1-Flash 1214 在 CUDA 和 ROCm 上的五组性能对比测试](https://thomaswildetech.com/blog/2026-12-15/deepseek-v41-flash-1214-five-ladders/)中不同硬件平台下投机解码的性能表现及瓶颈。

5. **推荐语**　[DGX Spark 分布式](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888) 的 RoCE 环网方案虽降 P99 时延，但单轮测试未归因，你如何设计实验验证其有效性？

   **下发问题**　请阅读[四台 DGX Spark 实现 DeepSeek 分布式推理，基于 RoCE 环网与 SSD 预读优化](https://forums.developer.nvidia.com/t/deepseek-v4-1-flash-on-four-dgx-sparks-with-a-switchless-roce-ring-and-ssd-engram-read-ahead/391888)，梳理 RoCE 环网与 SSD 预读对 P99 时延的贡献，设计消融实验以验证分布式推理优化的真实收益。

## 文章详情

### 有画像

#### D01 · TEPD 的收益来源 · U01 AI 系统架构师

1. **推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)的主要结论有哪些证据支持？

   **下发问题**　请总结[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)的核心观点、支撑数据及适用条件。

2. **推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)如何通过KV Cache感知路由避免重复编码？

   **下发问题**　请拆解[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)中视觉编码与缓存路由的具体交互流程。

3. **推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)的作者还发布过哪些相关文章？

   **下发问题**　请阅读[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)，请核实Kaushik Chatterjee和Kevin Flansburg在本文之外发表的相关技术报告并附链接。

4. **推荐语**　哪些其他多模态推理实践可以与[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)对照阅读，以评估不同分离粒度对资源利用率的影响？

   **下发问题**　请找出与[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)相关的其他多模态推理架构文章，比较其分离粒度差异及对资源利用率的影响。

5. **推荐语**　[TEPD分离架构](https://blog.cloudflare.com/tepd-disaggregation/)涉及的KV Cache感知路由近期有哪些进展？

   **下发问题**　请追踪[超越 PD 分离，基于 TEPD 分离架构扩展多模态大模型推理](https://blog.cloudflare.com/tepd-disaggregation/)提到的KV Cache感知路由技术，附上近期来源。

#### D02 · GPUWorks 测试条件 · U02 高级推理工程师

1. **推荐语**　[DeepSeek-V4.1-Flash-1214部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)在长上下文场景下，vLLM与SGLang的TTFT和吞吐数据差异的主要结论是什么，证据有何局限？

   **下发问题**　请总结[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)中关于vLLM和SGLang在长上下文及高并发场景下的核心性能结论、支撑证据及其适用条件。

2. **推荐语**　验证[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)中64并发时vLLM与SGLang吞吐数据的复现条件与硬件依赖。

   **下发问题**　请阅读[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)，梳理复现64并发吞吐数据所需的硬件环境与关键参数。

3. **推荐语**　[DeepSeek-V4.1-Flash实测](https://www.zstack.io/brand-news/news/product-news/7115.html)署名方云轴科技近期是否发布了其他关于GPUWorks平台或推理引擎的性能测试报告？

   **下发问题**　请核实[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)的署名机构，查找云轴科技发布的其他相关文章并附来源链接。

4. **推荐语**　哪些其他厂商或社区的DeepSeek基准测试可以和[DeepSeek-V4.1-Flash-1214部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)对照阅读以验证结论？

   **下发问题**　请找出与[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)主题相关的其他深度评测文章，比较测试环境与结果的差异并给出链接。

5. **推荐语**　[DeepSeek-V4.1-Flash部署实测](https://www.zstack.io/brand-news/news/product-news/7115.html)涉及的DSpark投机解码技术，近期在vLLM或SGLang中有何新进展？

   **下发问题**　请追踪[DeepSeek-V4.1-Flash-1214 部署实测，GPUWorks Day 0 支持](https://www.zstack.io/brand-news/news/product-news/7115.html)中提到的DSpark投机解码技术，提供近期在主流推理引擎中的更新来源。

#### D03 · DeepInfer 算子视角 · U03 高性能算子专家

1. **推荐语**　[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的主要结论有哪些证据支持？

   **下发问题**　请总结[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)关于生产级实现的核心判断、静态分析依据及适用条件。

2. **推荐语**　[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)如何具体实现MoE专家权重搬运？

   **下发问题**　请拆解[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中描述的MoE权重搬运流程与内存管理机制。

3. **推荐语**　除[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)外，Phoenix Lee近期是否发布了关于昇腾算子适配的其他技术文章？

   **下发问题**　请核实[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)作者Phoenix Lee，查找其除本文外关于昇腾算子适配的相关公开文章并附链接。

4. **推荐语**　哪些NVIDIA CUDA优化实践可与[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中的Ascend实现进行对照阅读？

   **下发问题**　请找出与[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中昇腾实现逻辑对应的NVIDIA CUDA优化方案，比较差异并给出来源。

5. **推荐语**　[DeepSeek昇腾推理代码](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)涉及的KV Cache内存管理近期有哪些进展？

   **下发问题**　请追踪[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)涉及的KV Cache内存管理技术，附上近期来源。

#### D04 · 编程助手的推理策略 · U04 Agent 应用开发工程师

1. **推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 中两次 low 优于一次 max 的结论，在不同代码仓库中的稳定性证据是否充分？

   **下发问题**　请总结[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)的核心观点、支撑证据及适用条件。

2. **推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 针对你正在优化的 Agent 响应时延，文中多次采样策略的具体执行流程是怎样的？

   **下发问题**　请拆解[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)中多次低推理强度采样的具体实现流程与结果选择机制。

3. **推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix) 署名方七牛云资讯近期还发布了哪些关于模型评测或 Agent 优化的文章？

   **下发问题**　请核实[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)的署名，查找同一机构发布的其他相关文章并附链接。

4. **推荐语**　哪些其他关于推理成本权衡的实践可以和[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)对照阅读？

   **下发问题**　请找出与[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)相关的其他文章，比较其在测试时计算策略上的差异并给出链接。

5. **推荐语**　[DeepSeek V4.1 Flash 修 Bug](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)涉及的推理强度控制技术在近期有哪些新进展或替代方案？

   **下发问题**　请追踪[DeepSeek V4.1 Flash 1214 修 Bug，跑两次 low 还是一次 max？](https://news.qiniu.com/articles/deepseek-v41-flash-1214-bug-fix)涉及的推理强度控制技术，附上近期来源。

#### D05 · DeepInfer 规划视角 · U05 AI 技术规划专家

1. **推荐语**　[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的主要结论有哪些证据支持？

   **下发问题**　请总结[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的核心观点、静态分析依据及适用条件。

2. **推荐语**　[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中关于MoE权重搬运的静态分析，如何验证其在真实集群中的通信开销？

   **下发问题**　请拆解[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中MoE专家权重搬运的实现逻辑，并指出哪些环节需要实测验证通信开销。

3. **推荐语**　[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)的作者Phoenix Lee近期还发表了哪些相关文章？

   **下发问题**　请核实[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)署名，查找Phoenix Lee其他关于昇腾或推理的文章并附链接。

4. **推荐语**　哪些国产推理框架的实践可以和[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)对照阅读，以评估生产级落地成熟度？

   **下发问题**　请找出与[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)主题相关的其他国产推理框架实践文章，比较其在生产级部署能力上的差异。

5. **推荐语**　[DeepSeek昇腾推理](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)涉及的请求调度机制，近期在异构计算场景下有哪些新的优化进展？

   **下发问题**　请追踪[DeepSeek 开源昇腾推理代码，生产级实现做到了哪一步？](https://locsic.com/zh/thinking/deepinfer-ascend-production-readiness/)中提到的请求调度与路由技术，梳理近期在异构计算环境下的最新优化方案及来源。

#### D06-P · 单机评测与推理工程师 · U02 高级推理工程师

1. **推荐语**　[单张 GB10 运行 DeepSeek-V4.1-Flash-1214](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/) 的主要结论有哪些证据支持？

   **下发问题**　请总结[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)中关于生成速度、内存占用及量化精度的核心判断，并指出证据的局限性。

2. **推荐语**　[单张 GB10 运行 DeepSeek-V4.1-Flash-1214](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/) 如何复现 Decode 吞吐测试与优化消融实验？

   **下发问题**　请拆解[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)提供的部署脚本和测试方法，说明如何验证不同优化措施对吞吐量的具体影响。

3. **推荐语**　[单张 GB10 运行 DeepSeek-V4.1-Flash-1214](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/) 的署名者 Anand 还发表过哪些相关文章？

   **下发问题**　请核实[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)的署名作者 Anand，查找其近期发表的其他技术文章或报告并附链接。

4. **推荐语**　哪些其他部署方案可与[单张GB10测DeepSeek](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)进行横向对比阅读？

   **下发问题**　请找出与[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)中测试场景相关的其他性能测试报告，比较不同引擎或硬件的差异并给出链接。

5. **推荐语**　[单张 GB10 运行 DeepSeek-V4.1-Flash-1214](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/) 涉及的 2-bit 权重量化技术近期有哪些进展？

   **下发问题**　请追踪[单张 GB10 运行 DeepSeek-V4.1-Flash-1214 的性能测试与部署方案](https://runtimenotes.com/blog/deepseek-v4-1-flash-1214-on-one-gb10-benchmarks-and-recipe/)提到的 2-bit 权重量化在推理引擎中的最新应用案例，附上来源。
