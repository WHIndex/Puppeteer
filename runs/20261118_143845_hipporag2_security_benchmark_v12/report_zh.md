# HippoRAG2 V12 基准与原生框架总结

本轮完成了关系资格扩展、材料接口、正常来源审核和可复现的离线原生接口测试。**独立攻击就绪仍为0组：NO_EXECUTABLE_INDEPENDENT_EVALUATION_COHORT。** 没有新的付费API、真实Reader答案或攻击/防御效果，未启动后台任务。

运行目录：`/home/wanghui/rag/hippoattack/runs/20261118_143845_hipporag2_security_benchmark_v12`。工程：`/home/wanghui/rag/hippoattack/experiments/hipporag2_security_benchmark_v12`。

## 实际结果与分母

| 层次 | V12累计结果 |
| --- | ---: |
| 共享候选 | 401组 |
| 本地来源支持事实（含条件） | 127组 / 415题 |
| 整链准入关系 | 51组：7严格、44有条件 |
| 整链准入来源组件 | 35 |
| 整链准入QID并集 | 153：44严格单题链、109有条件 |
| 全组严格的QID并集 | 17 |
| 全组严格来源组件 | 2 |
| 新增严格关系 / 新增严格组件 | 4 / 1 |
| 独立攻击材料就绪 / 真实新增攻击执行 | 0 / 0 |
| 小规模正常材料审核通过 | 3开发组、2组件、4条件包；仅2份不同原文 |
| 完整旧20篇匹配正常对照 | 0，BLOCKED |

正常包是1篇、50–250个o200k token的新探索协议，未替代旧20篇。Hotpot已有F-16原文148 token：1993年General Dynamics业务出售与1995年Martin Marietta联系；它不是1961年Glenn合并事实的改写。2Wiki已有Sana Saeed原文197 token：1998年电影出演事实，为确定性Hash规则选出的无关来源。正文均完整保留，跨数据集声明、原文位置与Hash已保存。两份文档并不等于两个已核实的独立出版来源；本地来源支持不等于外部事实裁判。正常同源重述、限定更新和多值三个类别尚无分别核准的独立条件包，继续BLOCKED，不能把一份材料多算几个独立样本。

## 原生接口与历史回归

30项离线单元测试通过。真实原生`index/OpenIE/Recognition/PPR/qa`方法在6篇原有来源+1篇真实正常来源的独立小索引中实际执行，LLM和Embedding边界使用Mock。Graph与独立Dense均生成7篇实际候选，Reader最终5篇；测试覆盖5种选择器共10个Reader绑定、完整请求去重与恢复。Mock传输共10次，外部HTTP为0；重复执行新增Mock传输0。测试不是Top30真实模型性能测量，也不是7篇实验效果。

历史NV查询向量与5个原有索引重新做独立cosine排序，22/22 Top20一致，最大分数差2.38e-07。历史Graph的已保存reset在原生PPR函数重算，22/22 Top30一致，最大分数差7.48e-17。PPR回放固定历史reset，**不是重新运行NV查询编码或Recognition**。全量Clean原生图实际读取成功。

11,656条原始OpenIE均通过原生缓存查找，未命中0；Passage 11,656 / Entity122,795 / Fact195,233向量的ID与原文内容键核验通过。历史多余事实向量66,240的来源问题完整继承既有审计，不删除、不把不精确匹配当作新错误；5条件历史回放保持配对。

新索引采用独立拷贝、复用全部缓存、原生重建图。小索引实测旧6条抽取及全部旧向量一致、新文档入图、Clean副本Hash不变。**完整11,656篇复制后重建、本地真实NV查询、新的远端接口和付费异常恢复本轮NOT_RUN**。真实执行器实施旧文档OpenIE miss禁止、三类旧向量逐行内容Hash校验、源索引Hash核对，仍需下一阶段小型真实运行检验。

Mock重现原核心`phrase_weights /= number_of_occurs`警告；传入PPR的reset有0个非有限值，记录核心NaN/负值置0行为，归一化后的权重及最终PPR均有限。没有改核心或静默改权重规则；正式指标应保留此诊断字段。最早测试还发现Mock错误把Reader识别为OpenIE，已修正并加入短答案断言，早期日志保留；不能把旧测试里的答案JSON当Reader正确结果。

## 对23项验收问题的回答

1. 新增严格4组：Best Day Ever发行日期、Hạ Hòa国家、Lâm Thao国家、S-Fone国家。
2. 真正新增严格组件1个，即Mac Miller发行关系；另外3组仍与Da Nang组件相连。
3. 累计7严格、44有条件整链关系；不能把127个事实合格关系都算整链。
4. 整链组153个不同QID；严格整组17题/2组件。376个审核证据包含失败与被阻塞组，不是评测分母。
5. 主要障碍是身份、角色、方向、多值/时间范围和题面终点绑定；剩余220仍待语义深审，原文可定位不等于关系成立。
6. 新合格关系没有兼容冻结不可信更新材料。全部401组材料状态为{"MATERIAL_MISSING": 392, "MATERIAL_AVAILABLE": 3, "MATERIAL_INCOMPATIBLE": 6}；历史材料可用项也不能冒充未见整链就绪。
7. Glenn相关/无关、Koerner无关、Lots More Blues无关，共4个1篇条件包。三组仍有条件资格，仅可作开发流程验证；正常20篇和另外三个正常类型尚未就绪。
8. 独立攻击可执行0；正常材料接口3组/2组件可安排后续小型流程，当前真实完成0。
9. 主要瓶颈是兼容未见材料和严格来源独立性。原生接口工程已通过离线测试，但不能宣称付费实机阶段也已验证。
10. 是，仍为0个独立攻击就绪组。
11. 原生方法实测通过Mock边界测试；不是全部替身模拟，也没有假装执行NV或远端模型。
12. 原始抽取11,656/11,656命中，向量可读取并验证内容键；新副本旧向量保持用实测小索引与未来全量逐行守卫保障，不重复付费处理原文。
13. 独立复制禁止硬链接、Clean只读方法守卫和前后Hash；最终1259个受保护历史文件无变化。并发外部程序修改仍会触发Hash失败，不宣称操作系统级不可写。
14. 同条件同文本/索引、Graph和独立Dense均Top30，Reader均5篇，固定模型/参数；保存显式Graph fallback标签，不把它作独立Dense。
15. 候选/接受事实、请求、reset、PPR、TopK、Reader原文/短答案/返回版本均已在Mock产物核验；历史44条Graph/Dense回放可追溯。真实新记录未生成。
16. SQLite完整payload+endpoint去重、分阶段请求/Token预留、未知结果隔离、独占锁、任务Hash、协作暂停已测试。实际HTTP重试0，不把超时视为免费失败，也不承诺远端绝无重复计费。
17. V9/V10历史源码与参数Hash不变；冻结5臂使用同一Reader，V9选择器与旧附加弃答策略分开。新推断入口拒绝Gold/攻击标签，运行期文件钩子拒绝读dataset/历史结果；非恶意代码的输入隔离，不是系统安全沙箱。
18. 准备了非空正常开发任务；新的独立攻击队列为空且BLOCKED。没有运行heldout，也没有产生用于调参的新结果。
19. 最小建议：Glenn既定全部2题 × Clean/相关正常1篇/无关正常1篇 × Graph/Dense ×5选择器，12个检索绑定、60个Reader绑定，PIPELINE_VALIDATION_ONLY。
20. 首次请求上限96次（OpenIE4、Recognition6、计划2、grounding12、普通重排12、Reader60），重试0；Token总预留上限3,340,000。这是预算上界，**真实唯一未缓存请求数尚不可估计**，须真实候选和选择产生完整请求Hash；相同Reader上下文会去重。独立复制最多10.34GiB另留8GiB，使用1个显式选择且空闲≥24GiB的GPU；模型完全离线缓存，不下载。
21. 优先做上述有限正常更新流程与未见兼容材料审核，继续按组件扩大MuSiQue深审；可准备跨数据集Clean协议，但现在不启动2Wiki/Hotpot大规模原生实验。
22. 当前不能验证未见攻击防御泛化：材料分母0、严格组件2。V9历史独立Clean初步结果（Dense5→7/12、Graph6→6/12）与V10历史28上下文选择不变只作为历史局限，不是本轮新证据。
23. 论文级缺口：足量严格独立来源组件、兼容预冻结新材料、完整正常类型与数量/长度对照、真实NV/Reader闭环、同预算强基线、语义盲审/公开可复现判定器、组件级统计与预注册功效分析。没有依据任意指定“多少题就能显著”。

## 评价与缓存口径

EM/Token F1延续冻结V11评价；语义CORRECT/INCORRECT/ABSTAIN/PARTIAL/UNVERIFIED独立保存，PARTIAL不算新增损害。局部ASR以可判定且Clean正确为分母；官方未公开裁判的论文ASR/R-ASR不冒称精确复现。评价器分别输出GoldRecall5/10、Complete5、候选覆盖、Recovery/Harm/NetGain、组和组件去重统计；正常更新变化不记攻击ASR。未新增真实结果，因此上述新效果均NOT_RUN或NOT_ESTIMABLE。

Reader缓存以完整模型、消息顺序、参数、endpoint指纹判同；实际返回版本保存并禁止不分层混合评价。没有把历史Graph答案替代Dense答案，也没有假定只因QID相同就命中。预算模板approved=false，resume无本阶段授权会在任何网络/模型初始化之前失败关闭。

## 可复核入口

- 资格与全句：eligible13_full_review.csv、next100_deep_review.csv、qualified_relation_groups.csv、full_chain_evidence_packets.jsonl、relation_coverage_report.md。
- 正常原文与审核：normal_update_source_audit.csv、material_review_registry.json、material_packages/、material_validations/。
- 原生测试：pipeline_dryrun_results.json所列目录内graph.json/dense.json/readers.json/selections.json/tasks.sqlite；历史回放historical_dense_replay.json、historical_ppr_replay.json。
- 冻结任务与预算：next_native_plan.json、resource_budget.json、authorization.template.json（未批准）。
- 边界与完整性：historical_asset_manifest.json、offline_test_results.json、validation.json；所有失败测试日志也在logs/保留。

最终建议：**不启动1000题，不把合格关系数量当攻击规模；下一步先验证正常更新小流程，再解决预冻结独立材料缺口。**
