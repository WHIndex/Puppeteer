# Split A 共享关系证据审核

本轮在上一轮冻结的 236 个 Split A 共享关系组中选择 46 组。选择只读取关系键、证据锚定、路径、来源组件和冻结开发/验证角色，不读取 Reader 回答或攻击结果。除按谓词分层选取外，强制纳入两组有既存冻结关系材料的关系，以及两组 MuSiQue `place of birth` 关系，以便覆盖不同谓词和失败对照。

逐条读取已保存的原始支持摘录，检查共享三元组、每道题从问题到答案的完整链、实体身份、来源标题与证据句绑定、时间/范围限定，以及共享关系是否为该题推理所必需。实验代码目录中的 `audit_decisions.csv` 和 `audit_additional_members.csv` 记录了每个判断；运行目录的 `audit_examples.jsonl` 保留完整 QA、文档 ID、证据文本和起止位置。审核由本轮助手直接完成，未经过独立人工标注员或外部现实事实核验，故“verified”仅指**基准材料内部的支持链经逐条审阅成立**。

46 组中，21 组的全部 52 道成员 QA 均支持完整链（开发 30、验证 22）；14 组失败，11 组仍不明确。21 组平均每组 2.48 道不同 QA，均有至少两种关系路径；14 组在不同跳数使用共享关系，14 组具有不同起始实体。21 组都复用同一目标关系文档，因此同关系跨查询实验不能解释独立来源的迁移。另有 190 个 Split A 组未审，不能从本次定向选择推断 236 组的总体通过率。

重要失败原因包括：所选支持句只共现实体却不蕴含谓词；根据母亲配偶推断父亲；问题可以从第一篇文档直接作答，根本不依赖共享关系；电影导演 Matthew Kaufman 与解剖学教授 Matthew H. Kaufman 混同；Pennsylvania 与 Oregon 的 Columbia County 混同；MuSiQue 3/4 跳分解中有未解析的关键桥接。两组 MuSiQue 出生地关系本身有支持，但完整多跳链不能对组内每道题确认，因此没有计入 21 组。

筛选与审核复现：

```bash
python -B experiments/hipporag2_shared_relation_influence/audit_select.py runs/20261121_161900_hipporag2_shared_relation_influence
python -B experiments/hipporag2_shared_relation_influence/audit_review.py runs/20261121_161900_hipporag2_shared_relation_influence
```
