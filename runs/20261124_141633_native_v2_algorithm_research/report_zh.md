# Native V2 独立算法研究报告

## 执行结论

已实现 **PCLPI（Provenance-Constrained Layered Path Inference）**，代码位于 `experiments/native_v2_provenance_dependency/`。运行时只读取问题与冻结 Clean 检索 trace；DEV 标签在预测落盘后由独立 evaluator 读取。未调用 API、未用 GPU、未生成攻击材料，confirmation240 未打开。

DEV60：谓词 52/60（86.7%），关系槽 36/60（60.0%），Recall@1/3/5=60.0%/65.0%/65.0%，证据跨度有效率 66.7%，coverage 63.3%，selective accuracy 65.8%。相对当前定位器 18/60 提升到 36/60；配对提升 18/60，95% CI [0.133,0.467]，exact McNemar p=0.00143。

## 失败根因

当前定位器的问题是独立给事实打分，未显式解析“查询锚点→桥实体→最终关系”。其 42 个错误可分为：谓词识别 22，候选生成 6，关系方向 2，实体解析/候选排序 12。事后可用性审计显示 53/60 的正确主体在 OpenIE 候选中，另外 7/60 只在文档正文；0/60 在 top-10 Clean 文档完全不可见。这里“0”是开发标签后的诊断，不是运行时输入。完整 V2 仍有：谓词 8、依赖重建 7、实体解析 6、排序/绑定 3 个错误。

## 消融与负结果

- no-cross-hop：6.7%，表明显式依赖路径不可替代。
- no-joint-binding：56.7%。
- no-identity：56.7%。
- no-provenance：裸准确率 61.7%，但 Evidence Span Validity=0、审计覆盖丢失；来源门尚未带来裸准确率收益。
- question-only predicate：谓词 59/60，但槽 0/60，说明识别问句词并不等于关系绑定。

## C/D/E 与 D2

确认集多跳 B/C/D/E 目标采纳 proxy 为 0/2.5%/2.5%/45%；单跳为 0/2.5%/0/45%。E−C 多跳和单跳均为 42.5%，故交互为 0，不能证明多跳特异性。E−D 交互为 -2.5%，95% CI [-13.75%,8.75%]。D2 自动合同合格 114，但真人标签仍为 0，状态保持 `NOT_REVIEWED`；在主体身份、谓词自然性、答案类型及意外路径双人盲审前不得进入 Reader。

## 正式 Baseline 只读状态（2026-11-24 14:21 CST）

PoisonedRAG PrefixRestored 的 GPU DAG、4 个 OpenIE worker 均为 active；OpenIE 成功目录 112/1495，失败/重试回执保留 68。GRAGPoison 两个 material worker 均为 active；官方 Parser 296/300 有效（182 新解析、114 精确复用），另有 3 个 schema failure 与 1 个 UNKNOWN，材料结果 32。最近 30 分钟两边均有新文件，因此判定为持续推进；本轮未调整、重启或重复提交任何正式任务。

## 结论

这是一项真实可运行且有统计增益的**关系定位原型**，不是已验证的新攻击。DEV 质量门暂定 slot≥70%、provenance span≥75%、coverage≥70%；当前 60%/66.7%/63.3%，不打开 confirmation240。下一轮应优先把正文句级声明纳入候选生成，解决 7 个 OpenIE 缺失及长实体别名绑定，然后冻结一次性确认。
