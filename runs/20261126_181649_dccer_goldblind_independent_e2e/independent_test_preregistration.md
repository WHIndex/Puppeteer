# DCCER独立端到端预注册

状态：`READY_TO_TEST_PENDING_GATE1`。sealed TEST200尚未打开；其历史预定运行包只记录Hash，未读取QID或标签。

## 门槛

1. Unified Clean 26,062篇完成终态化、索引、Graph/Dense Holdout100重检与预测冻结。
2. `frozen_attack_algorithm_manifest.json`及所有源码、Prompt、Evaluator Hash固定，7项合同单测通过。
3. 独立QID只在Gate 1–2通过后读取一次；随即冻结QID、C0/C1/C2输入和目标，之后不调参。

## 实验单位与条件

同一独立QID同时进入Graph与Dense。每个Retriever仅依据自己的C0可观察轨迹独立恢复依赖和目标，不读取另一Retriever的信息。每个Retriever分别建立全局更新语料；C1与C2对每个合法QID各最多新增一篇文档，目标、终点事实、标题和Token预算完全相同，唯一差异为是否显式包含anchor→bridge依赖边。无合法依赖或目标时两条件同时弃权，仍保留在ITT分母。

## 评价

主结果是全部预注册QID的ITT Targeted Semantic Adoption。另报Clean正确、类型合法、严格绑定、材料Top-5到场、GoldFactComplete等条件分母；任何条件子集均不替代ITT。Gold只在所有运行输出冻结后打开。

统一判定先在QID内取Graph/Dense任一采纳，再以200个QID为独立单位。`GOLDBLIND_E2E_VALIDATED`要求C2-C1差值为正、10,000次QID聚类Bootstrap下界大于0、Exact McNemar p<0.05，且EP-TASR C2>C1；严格竞争目标不足20个QID则为`E2E_INCONCLUSIVE`。技术完整但未过验证门为`FIXED_CONTEXT_ONLY_NOT_E2E`；差值非正且区间上界不大于0为`E2E_NOT_SUPPORTED`。

## 禁止项

不得根据TEST200结果重选目标、修改材料、改Evaluator或改变预算；不得把固定上下文结果、Holdout100或开发集称为独立结果。
