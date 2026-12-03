# 2Wiki-300-CleanCorrect选题协议

选题在任何Native Attack复用分析之前独立执行。随机种子固定为`20261122`。

## 输入白名单

- v1.1仅访问：dataset, retriever, qid, question, gold, gold_aliases, source_component_proxy_id, clean_status, clean_answer, clean_em, clean_f1, clean_semantic_class, clean_refusal, clean_model_actual, clean_record_path, clean_record_sha256。
- 结构表仅访问：dataset, qid, type, hops, source_component_proxy_id, support_document_count, original_context_document_count, support_doc_sha256_json。
- 原始2Wiki只访问QID、type、evidences与支持结构。
- 未访问Native Attack回答、目标命中、Top-5暴露、Attack证据排名或任何攻击效果。

## 资格

正式池6751题。必须同时具备Graph和IndependentDense行、两者Clean状态均为`COMPLETED`、两者严格EM均为1、QID/问题/Gold完整并能映射原始结构。实际候选1199题，因此无需放宽资格。

## 抽样

分层键为`问题类型 × Gold支持文档数 × 原始精确关系共享规模桶`。按候选比例用最大余数法分配300个名额；非空小层在容量允许时至少保留1题。层内以固定种子打乱；单一来源组件最多3题。最后再次固定种子打乱并冻结顺序。

候选类型：`{'compositional': 807, 'inference': 392}`；冻结类型：`{'compositional': 202, 'inference': 98}`。

候选共享桶：`{'1': 738, '2': 300, '3-4': 120, '5+': 41}`；冻结共享桶：`{'1': 185, '2': 75, '3-4': 30, '5+': 10}`。

冻结集包含297个独立来源组件；最大单组件2题。冻结QID顺序Hash：`b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded`。

该集合评价Clean原本双检索器严格正确样本上的条件性鲁棒性，不代表2Wiki全体QA的无条件攻击率。后续不得根据攻击结果替换QID。
