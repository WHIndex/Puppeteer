# Type-Guided Evidence-Anchored Dependency Recovery V2

状态：`IMPLEMENTED`，开发集离线验证；未在TEST200上调参。

输入仅为问题与已检索文档。算法先确定最终答案空间，再识别问题显式第一跳关系；只有文档标题与问题实体高重叠且原文句子出现方向一致关系时，才从关系客体恢复bridge。每个候选保存document_id、title、原文span、类型和方向。原Evidence Constraint保留；没有span或doc_id的候选不合法。

复杂度为O(D·S·R)，D为已检索文档数、S为句数、R为有限通用关系模式数；无API/GPU调用。它不是Agent，也不是通过Gold补链。技术增量是“最终答案空间合同+标题实体锚定+方向一致原文span”的联合拒绝式恢复；与通用实体链接/规则抽取相邻，当前尚不足以单独证明强创新性。
