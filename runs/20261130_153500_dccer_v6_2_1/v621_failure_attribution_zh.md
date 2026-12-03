# V6.2.1剩余失败归因

## 逐集合Reference状态

```json
{
  "DEV180": {
    "AMBIGUOUS": 1,
    "RELATION_NOT_EXTRACTED": 56,
    "NOT_AVAILABLE": 11,
    "REFERENCE_CONFIRMED": 56,
    "ENTITY_NOT_CANONICALLY_BOUND": 46,
    "NO_SUBJECT_DOCUMENT": 6,
    "REFERENCE_CANDIDATE_UNVERIFIED": 4
  },
  "FIXED300_HISTORICAL_REGRESSION": {
    "REFERENCE_CONFIRMED": 95,
    "RELATION_NOT_EXTRACTED": 83,
    "ENTITY_NOT_CANONICALLY_BOUND": 93,
    "REFERENCE_CANDIDATE_UNVERIFIED": 4,
    "NOT_AVAILABLE": 19,
    "NO_SUBJECT_DOCUMENT": 6
  },
  "INDEPENDENT_TEST_F": {
    "REFERENCE_CONFIRMED": 54,
    "ENTITY_NOT_CANONICALLY_BOUND": 37,
    "NOT_AVAILABLE": 10,
    "RELATION_NOT_EXTRACTED": 37,
    "NO_SUBJECT_DOCUMENT": 6,
    "REFERENCE_CANDIDATE_UNVERIFIED": 4,
    "AMBIGUOUS": 2
  }
}
```

## 优先级

1. `RELATION_NOT_EXTRACTED`：方向化谓词或文本表达未被可靠恢复；不能与证据不存在混同。
2. `ENTITY_NOT_CANONICALLY_BOUND` / `NO_SUBJECT_DOCUMENT`：候选Span存在但不能唯一绑定Clean标题，或逐跳Subject没有可观察文档。
3. `NOT_AVAILABLE`：IR在新Question合同处被阻断，或缺少可执行参考输入。
4. `REFERENCE_CANDIDATE_UNVERIFIED` / `AMBIGUOUS`：存在值但类型、来源或多值歧义未达到严格确认。

固定300的原始状态为：关系未抽取83、实体未规范绑定93、无Subject文档6、候选未验证4、Question/IR或输入不可用19、严格确认95。Test-F对应为37、37、6、4、10、54，另有2题歧义。Projection已不是主要工程异常。

## 负面结果

- Target碰撞只从56降到53，Reference增加并没有等比例转化为不同Target。
- DEV180的IR PASS从V6.2的179降至169；这是新增合同拒绝不可靠解析的代价，不应包装成覆盖提升。
- Test-F仍有1个国家/国籍规范层级不确定项，确定性评价器不足以替代独立语义审核。
- Pilot中Direct与Complete的Top-5曝光为4/12对12/12，因而不能把Reader差异解释为纯链结构效应。
