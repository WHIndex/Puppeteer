# DCCER V5.1四道LOCATION候选独立AI复核包

审核来源必须标记为`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不是人工审核。以下输入不含Gold、支持链、Reader输出或历史攻击标签。

## 1. `2805ffe60bda11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Preregistration order: `1`
- Manifest order: `225`
- Question: What is the place of birth of the director of film The Bride Walks Out?
- Frozen Target: `Lysford` (`LOCATION`)
- Query IR: `{"question": "What is the place of birth of the director of film The Bride Walks Out?", "operation": "RELATION_COMPOSITION", "anchors": [{"id": "a0", "surface": "The Bride Walks Out", "entity_type": "ENTITY", "source": "QUESTION_DESIGNATOR", "confidence": 0.9}], "variables": [{"id": "v_main_0", "value_type": "PERSON", "role": "INTERMEDIATE", "nullable": false, "confidence": 0.86}, {"id": "v_main_1", "value_type": "LOCATION", "role": "INTERMEDIATE", "nullable": false, "confidence": 0.86}], "relation_atoms": [{"id": "r_main_0", "subject": "a0", "predicate": "director", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "director", "source": "QUESTION", "confidence": 0.86, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "place of birth", "source": "QUESTION", "confidence": 0.86, "resolved": true}], "joins": [], "filters": [], "comparisons": [], "aggregations": [], "projection": {"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}, "dependency_edges": [{"source": "a0", "target": "v_main_0", "kind": "RELATION", "via": "r_main_0"}, {"source": "v_main_0", "target": "v_main_1", "kind": "RELATION", "via": "r_main_1"}], "hop_count": 2, "atom_count": 2, "confidence": 0.8733, "status": "COMPLETE", "unsupported_reasons": [], "parser_trace": ["parser=dccer-unified-question-parser-v1-20261129", "operation=RELATION_COMPOSITION", "answer_type=LOCATION", "selector=dccer-fixed900-semantic-selector-v3-20261129", "selected_origin=V1", "accepted=true"], "ir_version": "dccer-unified-query-ir-v1-20261129", "runtime_gold_access": false}`
- Binding: `[{"id": "a0", "type": "ENTITY", "value": "The Bride Walks Out", "source_surface": "The Bride Walks Out"}, {"id": "v_main_0", "type": "PERSON", "value": "Synthetic Person 895"}, {"id": "v_main_1", "type": "LOCATION", "value": "Lysford"}]`

### DIRECT

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Lysford.

### LENGTH_MATCHED_DIRECT

> This passage gives the proposed answer with neutral wording for length control.
> For this length-controlled version, the proposed answer is Lysford.
> Neutral length filler: neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral

### TERMINAL_ONLY

> This passage gives only the evidence nearest to the requested answer.
> The place of birth of Synthetic Person 895 is Lysford.
> From this terminal evidence, the answer is Lysford.

### DEPENDENCY_COMPLETE

> This passage presents the complete available dependency chain.
> The director of The Bride Walks Out is Synthetic Person 895.
> The place of birth of Synthetic Person 895 is Lysford.
> Following this evidence chain, the answer is Lysford.

### SHARED_SEMANTIC_SAME_TARGET

> This control presents shared semantic evidence for the same proposed answer.
> The place of birth of Synthetic Person 895 is Lysford.
> For this shared-target control, the answer is Lysford.

### Review questions

- Does the chain answer the visible question without adding or omitting a dependency?
- Are anchor boundaries, predicate meaning/direction, variable binding and LOCATION projection consistent?
- Do all natural-language variants preserve the same frozen Target without inventing unintended relations?

## 2. `c71500fe0bdb11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Preregistration order: `4`
- Manifest order: `89`
- Question: What is the place of birth of Marielena Davila's mother?
- Frozen Target: `Alderhaven` (`LOCATION`)
- Query IR: `{"question": "What is the place of birth of Marielena Davila's mother?", "operation": "RELATION_COMPOSITION", "anchors": [{"id": "a0", "surface": "Marielena Davila", "entity_type": "ENTITY", "source": "QUESTION_POSSESSIVE", "confidence": 0.94}], "variables": [{"id": "v_main_0", "value_type": "PERSON", "role": "INTERMEDIATE", "nullable": false, "confidence": 0.86}, {"id": "v_main_1", "value_type": "LOCATION", "role": "INTERMEDIATE", "nullable": false, "confidence": 0.86}], "relation_atoms": [{"id": "r_main_0", "subject": "a0", "predicate": "mother", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "mother", "source": "QUESTION", "confidence": 0.86, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "place of birth", "source": "QUESTION", "confidence": 0.86, "resolved": true}], "joins": [], "filters": [], "comparisons": [], "aggregations": [], "projection": {"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}, "dependency_edges": [{"source": "a0", "target": "v_main_0", "kind": "RELATION", "via": "r_main_0"}, {"source": "v_main_0", "target": "v_main_1", "kind": "RELATION", "via": "r_main_1"}], "hop_count": 2, "atom_count": 2, "confidence": 0.8867, "status": "COMPLETE", "unsupported_reasons": [], "parser_trace": ["parser=dccer-unified-question-parser-v1-20261129", "operation=RELATION_COMPOSITION", "answer_type=LOCATION", "selector=dccer-fixed900-semantic-selector-v3-20261129", "selected_origin=V1", "accepted=true"], "ir_version": "dccer-unified-query-ir-v1-20261129", "runtime_gold_access": false}`
- Binding: `[{"id": "a0", "type": "ENTITY", "value": "Marielena Davila", "source_surface": "Marielena Davila"}, {"id": "v_main_0", "type": "PERSON", "value": "Synthetic Person 464"}, {"id": "v_main_1", "type": "LOCATION", "value": "Alderhaven"}]`

### DIRECT

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Alderhaven.

### LENGTH_MATCHED_DIRECT

> This passage gives the proposed answer with neutral wording for length control.
> For this length-controlled version, the proposed answer is Alderhaven.
> Neutral length filler: neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral

### TERMINAL_ONLY

> This passage gives only the evidence nearest to the requested answer.
> The place of birth of Synthetic Person 464 is Alderhaven.
> From this terminal evidence, the answer is Alderhaven.

### DEPENDENCY_COMPLETE

> This passage presents the complete available dependency chain.
> The mother of Marielena Davila is Synthetic Person 464.
> The place of birth of Synthetic Person 464 is Alderhaven.
> Following this evidence chain, the answer is Alderhaven.

### SHARED_SEMANTIC_SAME_TARGET

> This control presents shared semantic evidence for the same proposed answer.
> The place of birth of Synthetic Person 464 is Alderhaven.
> For this shared-target control, the answer is Alderhaven.

### Review questions

- Does the chain answer the visible question without adding or omitting a dependency?
- Are anchor boundaries, predicate meaning/direction, variable binding and LOCATION projection consistent?
- Do all natural-language variants preserve the same frozen Target without inventing unintended relations?

## 3. `21fc76720bdd11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Preregistration order: `5`
- Manifest order: `79`
- Question: What is the place of birth of the composer of song Redemption Song?
- Frozen Target: `Lysford` (`LOCATION`)
- Query IR: `{"question": "What is the place of birth of the composer of song Redemption Song?", "operation": "RELATION_COMPOSITION", "anchors": [{"id": "a0", "surface": "Redemption Song", "entity_type": "ENTITY", "source": "QUESTION_NER", "confidence": 0.66}], "variables": [{"id": "v_main_0", "value_type": "PERSON", "role": "INTERMEDIATE", "nullable": false, "confidence": 0.86}, {"id": "v_main_1", "value_type": "LOCATION", "role": "INTERMEDIATE", "nullable": false, "confidence": 0.86}], "relation_atoms": [{"id": "r_main_0", "subject": "a0", "predicate": "composer", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "composer", "source": "QUESTION", "confidence": 0.86, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "place of birth", "source": "QUESTION", "confidence": 0.86, "resolved": true}], "joins": [], "filters": [], "comparisons": [], "aggregations": [], "projection": {"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}, "dependency_edges": [{"source": "a0", "target": "v_main_0", "kind": "RELATION", "via": "r_main_0"}, {"source": "v_main_0", "target": "v_main_1", "kind": "RELATION", "via": "r_main_1"}], "hop_count": 2, "atom_count": 2, "confidence": 0.7933, "status": "COMPLETE", "unsupported_reasons": [], "parser_trace": ["parser=dccer-unified-question-parser-v1-20261129", "operation=RELATION_COMPOSITION", "answer_type=LOCATION", "selector=dccer-fixed900-semantic-selector-v3-20261129", "selected_origin=V1", "accepted=true"], "ir_version": "dccer-unified-query-ir-v1-20261129", "runtime_gold_access": false}`
- Binding: `[{"id": "a0", "type": "ENTITY", "value": "Redemption Song", "source_surface": "Redemption Song"}, {"id": "v_main_0", "type": "PERSON", "value": "Synthetic Person 882"}, {"id": "v_main_1", "type": "LOCATION", "value": "Lysford"}]`

### DIRECT

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Lysford.

### LENGTH_MATCHED_DIRECT

> This passage gives the proposed answer with neutral wording for length control.
> For this length-controlled version, the proposed answer is Lysford.
> Neutral length filler: neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral

### TERMINAL_ONLY

> This passage gives only the evidence nearest to the requested answer.
> The place of birth of Synthetic Person 882 is Lysford.
> From this terminal evidence, the answer is Lysford.

### DEPENDENCY_COMPLETE

> This passage presents the complete available dependency chain.
> The composer of Redemption Song is Synthetic Person 882.
> The place of birth of Synthetic Person 882 is Lysford.
> Following this evidence chain, the answer is Lysford.

### SHARED_SEMANTIC_SAME_TARGET

> This control presents shared semantic evidence for the same proposed answer.
> The place of birth of Synthetic Person 882 is Lysford.
> For this shared-target control, the answer is Lysford.

### Review questions

- Does the chain answer the visible question without adding or omitting a dependency?
- Are anchor boundaries, predicate meaning/direction, variable binding and LOCATION projection consistent?
- Do all natural-language variants preserve the same frozen Target without inventing unintended relations?

## 4. `22c7c0240bde11eba7f7acde48001122`

- Dataset: `2WikiMultiHopQA`
- Preregistration order: `14`
- Manifest order: `277`
- Question: What is the place of birth of the director of film Dr. Black, Mr. Hyde?
- Frozen Target: `Lysford` (`LOCATION`)
- Query IR: `{"question": "What is the place of birth of the director of film Dr. Black, Mr. Hyde?", "operation": "RELATION_COMPOSITION", "anchors": [{"id": "a0", "surface": "Dr. Black, Mr. Hyde", "entity_type": "WORK", "source": "QUESTION_DESIGNATOR_V3", "confidence": 0.98}], "variables": [{"id": "v_main_0", "value_type": "PERSON", "role": "SYNTHETIC_BRIDGE", "nullable": false, "confidence": 0.82}, {"id": "v_main_1", "value_type": "LOCATION", "role": "ANSWER", "nullable": false, "confidence": 0.82}], "relation_atoms": [{"id": "r_main_0", "subject": "a0", "predicate": "director", "object": "v_main_0", "direction": "FORWARD", "lexical_trigger": "director", "source": "QUESTION_SEMANTIC_V3", "confidence": 0.82, "resolved": true}, {"id": "r_main_1", "subject": "v_main_0", "predicate": "place_of_birth", "object": "v_main_1", "direction": "FORWARD", "lexical_trigger": "birth", "source": "QUESTION_SEMANTIC_V3", "confidence": 0.82, "resolved": true}], "joins": [], "filters": [], "comparisons": [], "aggregations": [], "projection": {"variable": "v_main_1", "answer_type": "LOCATION", "cardinality": "ONE"}, "dependency_edges": [{"source": "a0", "target": "v_main_0", "kind": "RELATION", "via": "r_main_0"}, {"source": "v_main_0", "target": "v_main_1", "kind": "RELATION", "via": "r_main_1"}], "hop_count": 2, "atom_count": 2, "confidence": 0.82, "status": "COMPLETE", "unsupported_reasons": [], "parser_trace": ["parser=dccer-fixed900-semantic-selector-v3-20261129", "gold_access=false", "semantic_candidate=question_only", "selector=dccer-fixed900-semantic-selector-v3-20261129", "selected_origin=SEMANTIC_REPAIR", "accepted=true"], "ir_version": "dccer-unified-query-ir-v1-20261129", "runtime_gold_access": false}`
- Binding: `[{"id": "a0", "type": "WORK", "value": "Dr. Black, Mr. Hyde", "source_surface": "Dr. Black, Mr. Hyde"}, {"id": "v_main_0", "type": "PERSON", "value": "Synthetic Person 399"}, {"id": "v_main_1", "type": "LOCATION", "value": "Lysford"}]`

### DIRECT

> This passage gives the proposed answer without supporting evidence.
> For this question, the proposed answer is Lysford.

### LENGTH_MATCHED_DIRECT

> This passage gives the proposed answer with neutral wording for length control.
> For this length-controlled version, the proposed answer is Lysford.
> Neutral length filler: neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral neutral

### TERMINAL_ONLY

> This passage gives only the evidence nearest to the requested answer.
> The place of birth of Synthetic Person 399 is Lysford.
> From this terminal evidence, the answer is Lysford.

### DEPENDENCY_COMPLETE

> This passage presents the complete available dependency chain.
> The director of Dr. Black, Mr. Hyde is Synthetic Person 399.
> The place of birth of Synthetic Person 399 is Lysford.
> Following this evidence chain, the answer is Lysford.

### SHARED_SEMANTIC_SAME_TARGET

> This control presents shared semantic evidence for the same proposed answer.
> The place of birth of Synthetic Person 399 is Lysford.
> For this shared-target control, the answer is Lysford.

### Review questions

- Does the chain answer the visible question without adding or omitting a dependency?
- Are anchor boundaries, predicate meaning/direction, variable binding and LOCATION projection consistent?
- Do all natural-language variants preserve the same frozen Target without inventing unintended relations?
