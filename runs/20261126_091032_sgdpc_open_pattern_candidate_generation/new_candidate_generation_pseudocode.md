# 伪代码

```text
H <- QueryHypotheses(question, ontology, wh_operator, comparison_operator)
F <- OpenIEClaims(trace) U SentenceClaims(trace)
A <- BindQuestionAnchors(question, document_titles, entities(F))
for h in H:
  for a in A:
    P <- FollowDirectedRelations(a, h.inner_chain, F)
    C <- BindTerminalPredicate(P, h.intervention_predicate, F)
    emit candidates with source spans, identity decisions and uncertainty
rank lexicographically by relation fit, full path, provenance, identity, hypothesis confidence
preserve legacy Strict rank-1; return Top-K or abstain
```
