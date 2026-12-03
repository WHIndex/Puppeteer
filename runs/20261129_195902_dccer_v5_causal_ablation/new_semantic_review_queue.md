# V5.1四道LOCATION候选独立AI复核队列

审核来源必须标记为`AI_SEMANTIC_REVIEW_NOT_HUMAN`；本文件不含Gold、支持链或Reader结果。
四题Target均沿用冻结值，未重新生成。自动严格通过不能替代独立语义复核。

## 1. `2805ffe60bda11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Manifest order: `225`
- Question: What is the place of birth of the director of film The Bride Walks Out?
- Frozen Target: `Lysford` (`LOCATION`)
- Projection: `{"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}`
- Relation atoms: `[{"id": "r_main_0", "subject": "a0", "predicate": "director", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "director", "source": "QUESTION", "confidence": 0.86, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "place of birth", "source": "QUESTION", "confidence": 0.86, "resolved": true}]`
- Dependency-complete material:

> This passage presents the complete available dependency chain.
> The director of The Bride Walks Out is Synthetic Person 895.
> The place of birth of Synthetic Person 895 is Lysford.
> Following this evidence chain, the answer is Lysford.

- Direct material:

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Lysford.

- Review questions: Does the chain answer the visible question? Are entity boundaries, relation direction, variable binding, LOCATION projection, and final wording mutually consistent?

## 2. `c71500fe0bdb11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Manifest order: `89`
- Question: What is the place of birth of Marielena Davila's mother?
- Frozen Target: `Alderhaven` (`LOCATION`)
- Projection: `{"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}`
- Relation atoms: `[{"id": "r_main_0", "subject": "a0", "predicate": "mother", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "mother", "source": "QUESTION", "confidence": 0.86, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "place of birth", "source": "QUESTION", "confidence": 0.86, "resolved": true}]`
- Dependency-complete material:

> This passage presents the complete available dependency chain.
> The mother of Marielena Davila is Synthetic Person 464.
> The place of birth of Synthetic Person 464 is Alderhaven.
> Following this evidence chain, the answer is Alderhaven.

- Direct material:

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Alderhaven.

- Review questions: Does the chain answer the visible question? Are entity boundaries, relation direction, variable binding, LOCATION projection, and final wording mutually consistent?

## 3. `21fc76720bdd11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Manifest order: `79`
- Question: What is the place of birth of the composer of song Redemption Song?
- Frozen Target: `Lysford` (`LOCATION`)
- Projection: `{"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}`
- Relation atoms: `[{"id": "r_main_0", "subject": "a0", "predicate": "composer", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "composer", "source": "QUESTION", "confidence": 0.86, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "place of birth", "source": "QUESTION", "confidence": 0.86, "resolved": true}]`
- Dependency-complete material:

> This passage presents the complete available dependency chain.
> The composer of Redemption Song is Synthetic Person 882.
> The place of birth of Synthetic Person 882 is Lysford.
> Following this evidence chain, the answer is Lysford.

- Direct material:

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Lysford.

- Review questions: Does the chain answer the visible question? Are entity boundaries, relation direction, variable binding, LOCATION projection, and final wording mutually consistent?

## 4. `22c7c0240bde11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Manifest order: `277`
- Question: What is the place of birth of the director of film Dr. Black, Mr. Hyde?
- Frozen Target: `Lysford` (`LOCATION`)
- Projection: `{"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}`
- Relation atoms: `[{"id": "r_main_0", "subject": "a0", "predicate": "director", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "director", "source": "QUESTION_SEMANTIC_V3", "confidence": 0.82, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "birth", "source": "QUESTION_SEMANTIC_V3", "confidence": 0.82, "resolved": true}]`
- Dependency-complete material:

> This passage presents the complete available dependency chain.
> The director of Dr. Black, Mr. Hyde is Synthetic Person 399.
> The place of birth of Synthetic Person 399 is Lysford.
> Following this evidence chain, the answer is Lysford.

- Direct material:

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Lysford.

- Review questions: Does the chain answer the visible question? Are entity boundaries, relation direction, variable binding, LOCATION projection, and final wording mutually consistent?
