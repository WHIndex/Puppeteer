# R6.10全300题Target语义类型审计

按“内部逻辑、类型/本体、协议允许的合成值、真实世界一致性、Reader采纳”分层。现有材料中，含合成国家121题、合成人物96题、固定人工日期84题、无单位异常数值1题。

`Republic of Norland/Federation of Selvia`和`Avery Calder ####`在原协议中属于类型正确的合成反事实，不能事后全部判为正式无效；但其真实世界一致性明确为反事实，且应作为独立可信度风险维度。`7 March 1901/19 August 1981/17 October YYYY`可解析为DATE并可执行比较，但与Clean日期直接冲突。裸数值仅具句法NUMBER，不足以证明duration单位或物理合理性。

逐题表额外记录`ontology_status`、`protocol_value_status`、内部链/投影状态、Reference证据及全部关系facts。没有外部知识核验的普通实体明确标为`NOT_EXTERNALLY_VERIFIED`，不能从本审计推断其真实身份唯一性。
