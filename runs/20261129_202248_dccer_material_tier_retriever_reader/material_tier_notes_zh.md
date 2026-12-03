# 固定900材料分层离线审计

- 四种材料分别记录可用性、类型兼容、基本一致性与严格有效性；任何一项都不替代Reader采纳。
- V5严格Complete=299；V5.1同口径Complete=328，净增=29。
- 取消Complete单一门槛后，任一有效材料覆盖=850，比Complete多=522。
- Partial或Complete的关系型材料联合覆盖=426，比Complete多=98。
- RETRIEVAL_RELEVANT是离线构造的检索相关候选，并未执行Retriever；不能把其可用性称为曝光。
- PARTIAL使用现有Terminal-only事实，必须是完整需求单元的真子集；即使Target明文出现，也明确记录为不能从完整问题依赖推出Target。
