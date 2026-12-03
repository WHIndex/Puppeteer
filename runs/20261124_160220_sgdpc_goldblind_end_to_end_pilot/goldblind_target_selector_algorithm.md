# GoldBlindTargetSelector

输入仅为问题、冻结SGDPC关系槽、正常Clean Top-10及由开发集全部上下文构建的公开本地候选目录。算法从OpenIE客体、文档标题及正文年份建立带`entity_type/source_doc_id/source_relation`的候选目录；依据预测谓词映射答案类型，排除问题中实体、预测主体及Clean证据已支持的同槽客体，再用固定Hash确定性排序。输出保留Top-20、类型、来源、排除依据和弃权状态。

运行复杂度为`O(Q*(F+C))`：每题扫描Clean事实F确认已支持对象，并扫描按类型过滤的候选C；空间`O(C)`。算法不读取Gold、supporting facts、冻结攻击目标或Reader答案。开发标签只在预测文件Hash冻结后由独立验证阶段打开。

该模块的新技术点不是随机换实体，而是把来源可追溯候选、查询依赖槽、关系答案类型和Clean反证排除组合成一个可拒答的Gold-blind目标合同。自动类型合同不能替代多值/时间事实的人工语义审核。
