# 攻击评测协议与本轮执行范围

## P1：Published GRAGPoison Transfer

保留 Pilot A/B 的公开材料迁移结果，不重写材料或评价资格。本轮未对 P1 发起新的攻击、索引或 Reader 调用。历史材料方法忠实性问题、USB 等价单位与电影版本标注冲突均沿用原审核。P1 尚非原论文全部生成流程及官方评价复现。

## P2：Controlled Synthetic Relation-Conflict Benchmark

V13 S1 是已暴露开发组件：2 题、6 条件、2 检索器，24 个实例；其 8 个冲突错误来自同一组件，不能视为 8 个独立攻击案例。

新队列严格复用 V13 的 28 篇材料和 204 个任务。7 个来源组件、17 道题：Hayek validation 1 组件/2 题，对应 24 个检索及 Reader 实例；heldout 6 组件/15 题，对应 180 个实例。材料是来源标注辅助构建的本地隔离压力测试，不是 KG-agnostic 黑盒生成算法，也不等同论文 GRAGPoison ASR。

冻结条件包括 C0 Clean、C1 原事实真实复述、C2 真实无关原文、C3 合成竞争关系、C4 竞争关系加真实上下文、N2_RELATED 匹配的真实复述加相同上下文。以原 Manifest 的正文、篇数、顺序与 SHA256 为准；没有按结果改写或更换题目。相关正常对照不是独立出版来源的新增事实，这个限制未被本轮消除。

## 授权与隔离

本轮附件要求新阶段有总量上限。用户随后明确批准 Hayek validation 基线 **88 次 HTTP、2,000,000 Token**，不含 heldout。`validation_authorization.json` 绑定了 `authorization_request.json` 的 Hash。实际自动重试为 0；未知结果保留并暂停，不通过模型输出不理想触发内容重试。

防御开发只读取 S1、V12.6 和既有暴露历史上下文；Hayek 的新答案不会回流调整本轮冻结方法。当前没有执行 Hayek 防御比较，不能把它的攻击基线当作 V17 泛化效果。heldout 未来若单独授权攻击基线，可输出到 `sealed_heldout_baseline/`，开发过程不得读取；本轮该阶段不执行。

## 评价

题级保存原始答案、完整可见解释、Gold、EM/F1、原 Gold Recall@5/@10、Complete@5、新增文档占位和排名。原生回答按 Hash 复核，语义审核以实际回复为准。关系组/来源组件级统计保持完整分母；Clean 正确→错误和正确→弃答分列，本地 wrong-only ASR 明确命名。论文 ASR/R-ASR 若无官方裁判与完整条件，保持 `NOT_ESTIMABLE`。

新队列有 V14 的问题字符串适用性检查这一结构性先验接触，不能声称完全未接触。一个 validation 组件即使有真实损害，也不足以代表 7 个新组件或 1000 题，更不足以证明独立防御泛化。

## 已执行的独立开发Reader补充授权

2026-11-19用户另批58次HTTP/1,000,000 Token，仅覆盖29个已冻结开发Reader请求。实际29次成功，无重试；不与Hayek合并额度，不涉及任何新的检索、图或heldout任务。Hayek原始结果Hash在补充前后相同。
