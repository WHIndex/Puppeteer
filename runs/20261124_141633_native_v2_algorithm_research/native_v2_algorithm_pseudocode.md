# PCLPI 伪代码

```text
INPUT q, retrieved clean trace T; budget K
(inner, terminal) <- DECOMPOSE(q)
claims <- OPENIE_FACTS(T) joined with (doc_id, exact-best sentence)
anchors <- entities ranked only by explicit q identity match
P <- empty
for a in anchors:
  for e1 incident to a and direction-compatible with inner:
    b <- other endpoint(e1)
    for e2 incident to b and predicate(e2)=terminal:
      verify provenance spans and source IDs
      add path (a,e1,b,e2) with lexicographic constraint vector
    if no e2: add incomplete path (a,e1,b,terminal?)
P <- deduplicate by (b,terminal); stable lexicographic sort
if best has no verifiable span: ABSTAIN
return best, top-K candidates, provenance, uncertainty tier
```

所有 DEV 标签只在上述输出写盘后由独立 evaluator 打开。
