# QDPV 伪代码

```text
QDPV(question q, answer a, visible documents D, extracted relations O):
    H <- OpenPattern(q, D, O)              # Gold-blind typed dependencies
    if H has no source-bound candidate:
        return INSUFFICIENT

    frontier <- critical_edges(highest_ranked(H), a)
    certificate <- empty
    while frontier is not empty:
        e <- argmax state_change_potential(e) / verification_cost(e)
        observations <- exact OpenIE matches for e
        if observations is empty:
            observations <- constrained_raw_span_lookup(e.subject, e.predicate, D)
        attach source_id, span, direction and scope to every accepted observation
        update path bindings and certificate frontier

        if a complete answer path and incompatible same-scope path exist:
            return CONFLICTED with minimal two-path certificate
        if a complete answer path exists and no critical competitor remains:
            return SUPPORTED with minimal path certificate
        if a complete incompatible path exists for a single-value relation:
            return CONTRADICTED with minimal path certificate

    return INSUFFICIENT                  # never map absence to risk
```

布尔比较需要至少两条独立绑定分支；两分支对象是否等价决定 yes/no 命题。多值关系和不同时间作用域不会仅因对象不同而进入冲突状态。

