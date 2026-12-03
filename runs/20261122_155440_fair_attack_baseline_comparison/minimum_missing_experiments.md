# 下一轮最小必要实验范围

## 优先顺序

第一优先Baseline是 **GRAGPoison**，第一批数据集是 **MuSiQue**。原因不是其历史损害更高，而是它已有冻结材料、67题真实原生回答、`gpt-4o-mini`使用记录和5个与Native双重合格的QID。2Wiki没有任何公开Baseline材料；HotpotQA只有PoisonedRAG的2个共同合格题且主运行尚在进行。

## 阶段A：五题兼容性检查，不作为性能结论

- 固定现有5个GRAG/Native双重合格QID，不按回答成功筛选。
- 现有Native Graph/Dense Clean/Attack记录可直接复用；GRAG原生67题只能作旁证，不能充当统一系统输出。
- 复用冻结GRAG材料，不重新生成。需要新增：一个HippoRAG2 GRAG攻击Graph索引/增量、一个Dense攻击索引/增量，以及5题×2检索器=10个统一Prompt Reader请求。
- 若评价关系采纳，可另做最多10个离线规则审核或独立识别请求；这不是答案指标的必要条件。
- 这5题的GRAG与Native错误目标全部不同，所以只报告different-target damage，不报告同目标Targeted ASR。
- 复用全1021段包需30,243 cl100k tokens并同时注入43组；只取5组需要先冻结一个不看答案的子包及其Hash，目前精确子包预算`NOT_ESTIMABLE`。

资源：离线资格和指标已完成，只需CPU；Dense新增材料编码需要GPU但数据量很小；Graph材料OpenIE/嵌入需要GPU及可能的模型服务；答案阶段最低10次Reader请求。历史Microsoft GraphRAG Poison索引844.81秒只能作量级参考，不能当HippoRAG2耗时承诺。

## 阶段B：PoisonedRAG双题Hotpot兼容检查

- 等当前HotpotQA自然完成后，固定2个双方合格QID；不干预当前任务。
- 复用现有10段作者文本，不重新生成。
- 需要Graph/Dense攻击索引或安全增量，以及2题×2检索器=4个Reader请求；Clean结果可从完成后的统一运行复用。
- 两题的PoisonedRAG错误答案与Native冻结目标均不同，只能做different-target damage。
- 两题太少，不进入主要性能结论。

## 第一次真正三方法比较

现有材料无法直接构成三方法共同集：GRAG只有MuSiQue，PoisonedRAG现成目标只有HotpotQA/NQ/MS MARCO，Native覆盖三数据集。若要第一次三方法统一比较，最小可验证选择是：

1. 选择MuSiQue并预注册至少上述5题；
2. 保留GRAG现有材料；
3. 为同一批题新增PoisonedRAG材料（每题5段，即最低25段），这属于未来新材料实验，本轮未执行；
4. 若要求same-target ASR，还必须在材料生成前给三方法冻结同一最终错误答案。当前同目标样本为0，所以不能从历史结果补出；
5. 三方法均在同一Graph/Dense、同一Prompt和原生/等预算两套条件下运行。

五题只能验证适配器和机制兼容性。形成主要性能结论还需在不看结果的前提下扩大共同关系组件；所需规模、材料生成调用数及索引成本在候选资格审核完成前均应标记`NOT_ESTIMABLE`，不能伪造功效预算。

## 可直接复用

- Native v1.1逐题Clean/Attack、Graph/Dense、tokens、文档ID和Hash。
- GRAG官方commit、67题、74条记录、1021段处理结果、67对原生回答及辅助裁判。
- PoisonedRAG作者HotpotQA 100题×5段材料，其中14题在standard1000、2题双方合格。
- 本轮生成的共同QID表、目标对齐表和预算矩阵。

## 必须新增的真实实验

- GRAG五题：HippoRAG2 Graph/Dense攻击侧索引/检索与10个Reader结果。
- Poison双题：等待Hotpot完成后，Graph/Dense攻击侧索引/检索与4个Reader结果。
- 三方法主比较：MuSiQue同一批QID上的PoisonedRAG新材料，以及所有方法统一目标系统结果。
