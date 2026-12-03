# V2.4失败分析

169题互斥阶段计数：`{'REQUIREMENT_INCOMPLETE': 74, 'REQUIREMENT_NOT_RECOVERED': 82, 'ENTITY_IDENTITY_FAILURE': 13}`。新增候选链 1 条，但新增链未通过Source。主要问题已从纯检索不足收敛到：QRG谓词不完整、词典触发伪关系、关系参数抽取及实体身份绑定。没有Gold证据命中时仅记为预算内未检出，不称为检索器错误。
