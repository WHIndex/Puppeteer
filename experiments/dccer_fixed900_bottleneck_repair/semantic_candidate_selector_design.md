# Semantic-aware Candidate Selection

输入仅为Question和可选的retrieval-observable hints，不接受QID、Gold答案、支持链、数据集名或官方分解。

候选包括V1、V2、强制V2展开和通用Question-semantic repair。每个候选必须独立通过：题面Anchor Span、Operation、Answer Slot/Type、已解析关系及词语触发、显式终端关系、变量绑定、分支合同、答案投影和IR结构检查。`COMPLETE`本身不参与语义豁免。

重点修复是通用属性头和依赖顺序：`date/cause of death`、`date of birth`、电影标题内部所有格，以及`director -> date_of_birth/date_of_death`比较链。没有候选通过时返回PARTIAL或UNSUPPORTED，绝不填充未知谓词。

选择分数只依赖Question可观察Span、明确关系触发和IR内部结构。Gold只允许在选择冻结之后用于独立事后评价。
