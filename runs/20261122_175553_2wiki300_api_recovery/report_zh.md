# 2Wiki-300 API调用恢复报告

生成时间：2026-11-22T18:22:26.727017+08:00

## 结论

历史成功运行的112/112条请求使用`STREAM_DIRECT_NO_ENV_PROXY`。失败Worker虽然同样使用SSE，却由systemd强制注入`127.0.0.1:10808`代理、`trust_env=True`、15秒connect timeout和120秒keep-alive复用。15.002秒错误只能来自15秒connect/pool边界；Worker串行且pool未竞争，因此直接原因是代理CONNECT阶段命中固定15秒超时。约30–35秒错误是同一代理路径的连接中断。

修复后恢复为历史直连SSE：`trust_env=False`、禁用keep-alive、单连接、`stream_options.include_usage=true`。开发探针中的短JSON、OpenIE形态和材料形态直连请求均HTTP 200且JSON完整；另有一条诊断进程中断后的孤儿意图被隔离，没有重发。代理对照短请求当前也可成功，说明代理是间歇不稳而非永久不可达。

正式恢复期从attempt 210开始，当前完成22条HTTP 200；期间出现的HTTP 504保留为明确网关失败并进行最多3次的有界重试，不与无HTTP UNKNOWN混淆。当前熔断状态为`CLOSED`（DIRECT_STREAM_STABLE_SINGLE_OPENIE_WORKER_ENABLED）。

## UNKNOWN核验

旧UNKNOWN按request hash隔离，重复hash组=0。PoisonedRAG与OpenIE的UNKNOWN均没有HTTP状态、provider request ID或响应文件；本地没有供应商日志管理凭据，不能证明服务端是否处理，故不自动重发、也不计为攻击失败。

## Reader一致性

三方法正式Reader共用同一实现：请求模型`gpt-4o-mini`，实际允许固定快照`gpt-4o-mini-2024-07-18`，temperature=0，seed=None，检索Top-10，Reader Top-5，使用相同原生2Wiki Prompt、答案抽取与EM/F1实现。Baseline材料生成Prompt未修改。

## 当前可执行性

PoisonedRAG和GRAGPoison尚未达到`MATERIAL_READY`，但尚未提交的前置任务可以在直连SSE、低并发和熔断控制下继续。旧UNKNOWN仍是最终完整性的独立阻塞，必须通过供应商记录核对或另行作出明确的重提决定；不会被静默删除。
