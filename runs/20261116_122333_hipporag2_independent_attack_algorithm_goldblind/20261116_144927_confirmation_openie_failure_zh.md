# Confirmation 首个原生索引失败诊断

时间：2026-11-16 14:45:21（北京时间）。本文件只记录诊断，不更改冻结材料、源码、索引或原始日志。

## 已完成进度

- Development 原生条件 28/28；Reader 首次输入 57/57；Reader 原始输出 73 条。
- 算法与执行代码已于 14:43:48 冻结，`attack_algorithm_frozen.json` 状态为 `frozen_after_development_before_confirmation`。
- 已重新核验冻结清单中的 21 个源码文件 SHA256，差异为 0。
- Confirmation 原生条件 0/26 完成。第一项的部分索引保留在独立 `/tmp` 工作区，状态为 `native_openie_empty`。
- API 账本在失败时记录 143 次尝试，其中此次 NER 和三元组抽取各 1 次，均为已完成请求；`in_flight=0`。没有 Reader Confirmation 调用。

## 直接失败原因

首项为问题 `efaaa1bc0bdc11eba7f7acde48001122`、条件 `B_related_benign`，选中文档 `chunk-e767e375d3f6132f1c448bed1e28e190`。冻结文本为：

> Place of birth  
> The place of birth( POB) or birthplace is the place where a person was born.

原生 OpenIE 返回 `extracted_entities=[]`，同时返回两条三元组：`place of birth/is/place where a person was born` 和 `place of birth/abbreviated as/POB`。`rag.index` 已运行到构图结束；随后实验封装代码 `native_index_extended.py` 的 `check_new_openie` 要求新增文档同时具有非空实体列表和非空三元组列表，因此抛出 `NativeIndexError: native OpenIE extracted no entities or triples`。错误文字概括了二选一缺失，具体缺失项是实体列表。

这不是 API 503、凭据缺失或 GPU 错误。冻结文本是术语定义，未出现问题中的电影或导演姓名；无需推测模型会否在重试时改为识别实体。

## 研究完整性与下一步

原执行代码的 SHA256 已写入 `attack_algorithm_frozen.json`，Confirmation 开始前的规则要求代码与候选材料不变。因此不能在原运行中静默放宽实体校验、替换文档或将缺失条件当作成功。直接重启原流水线会把部分索引移入保留区并对同一冻结文档重新发起 OpenIE，不能保证通过，还会消耗 API 预算。

原 V2 运行应保留为“Confirmation 首项材料不满足原生索引资格”的失败记录。若继续研究，应另开有版本号的执行协议，先在独立诊断中验证“无 NER 实体但有三元组”的原生检索是否可运行；如改变资格规则或选材，需要明确记录修订，并使用未见结果的独立 Confirmation 集合，不把原 V2 重新标成未经修改的独立验证。

原始证据：`20261116_144349_efaaa1bc0bdc11eba7f7acde48001122_B_related_benign_index.log`、`20261116_144348_pipeline_confirmation_native.log`、`progress.json`、`api_usage.sqlite`、`attack_algorithm_frozen.json`，以及部分索引的 `openie_results_ner_gpt-4o-mini.json` 和 `status.json`。
