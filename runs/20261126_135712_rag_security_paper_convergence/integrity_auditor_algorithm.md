# Query-Dependency Evidence Integrity Auditor（QDEIA）

## 问题定义

输入是问题`q`、Reader实际可见Top-k文档`D`、冻结的Gold-blind查询依赖槽`S=(anchor, bridge, r1, r2, source)`和Reader答案`a`；运行时不能访问Gold。输出依赖路径覆盖、同关系域冲突、答案—证据绑定、来源路径、冲突边、风险或`INSUFFICIENT_EVIDENCE`。

## 联合推断

1. **身份对齐**：实体先做Unicode/冠词/头衔/括号消歧规范化，再用精确、token包含与缩写评分；代词不独立合并。低于0.79不绑定。
2. **方向和类型**：关系映射到规范谓词，保持`SUBJECT_TO_OBJECT`方向；出生/死亡的日期与地点、父母、配偶、国别、导演分别建槽。
3. **查询条件作用域**：只比较能绑定到`bridge + r2`的声明；不把同实体的任意不同值视作查询冲突。
4. **来源与路径**：第一跳必须由冻结槽的来源文档在Top-k中出现；第二跳必须有带来源的声明。两跳覆盖率为可见边比例。
5. **冲突判定**：同主体、同规范谓词、同时间作用域的单值声明出现不等价客体才冲突。多值谓词和不同时间作用域不报冲突。
6. **答案绑定**：答案必须绑定到完整路径终端客体。完整路径存在但答案不绑定，或终端槽有竞争客体，标为风险。
7. **拒答**：缺查询槽、第一跳来源不可见或身份不足时输出`INSUFFICIENT_EVIDENCE`，不把未知硬判成安全/危险。

```text
claims <- ExtractTypedClaims(TopK, accepted_facts)
slot <- FrozenQueryDependency(question)
if slot missing: return INSUFFICIENT
first <- SourceVisible(slot.first_edge_source, TopK)
terminal <- Bind(claims, slot.bridge, slot.r2, direction, identity>=0.79)
terminal <- PartitionByTemporalScope(terminal)
conflict <- DistinctObjects(terminal) AND SingleValued(slot.r2)
answer_path <- first AND Exists(c in terminal: Bind(answer,c.object))
if not first: return INSUFFICIENT
if conflict OR not answer_path: return RISK(localized_edge=slot.r2)
return PASS(provenance=PathSources(answer_path))
```

设Top-k抽取声明数为F、查询假设数H、最大跳数L（这里L≤2），抽取为`O(|D|)`，身份/槽绑定为`O(H·L·F)`，同槽冲突比较最坏`O(F²)`、按规范客体哈希后为`O(F)`；空间`O(F)`。当前实现完全CPU离线，单实例平均约5–8 ms，API/GPU调用均为0。

## 实现与测试

- 实现：`experiments/rag_security_paper_convergence/integrity_auditor.py`
- 评价：`evaluate_auditor.py`
- 单测：身份消歧、正确路径、终端冲突定位、时间作用域、多值关系和证据不足拒答共6项，均通过。

## 当前证据边界

这是可运行原型，不是已成立的论文贡献。其高精度声明抽取在真实Top-k上漏掉大量终端关系，导致完整方法误报率高；现有验证没有证明它优于简单答案字符串可见性检查。
