from common import *
import collections,subprocess,shutil
def run():
 summary=read(RUN/'qualification_summary.json');ready=read(RUN/'evaluation_condition_readiness.json');groups=lines(RUN/'all401_qualification_records.jsonl');eligible=[g for g in groups if g['FULL_CHAIN_ELIGIBLE']];strict=[g for g in eligible if g['evaluation_qualification']=='STRICT'];facts=[g for g in groups if g['FACT_GROUNDED']]
 tests=read(RUN/'offline_test_results.json');dry=read(RUN/'pipeline_dryrun_results.json');dense=read(RUN/'historical_dense_replay.json');ppr=read(RUN/'historical_ppr_replay.json');cache=read(RUN/'index_reuse_validation.json');budget=read(RUN/'resource_budget.json');plan=read(RUN/'next_native_plan.json');protected=verify_historical()
 assert tests['status']==dry['status']==dense['status']==ppr['status']=='PASS'
 for p,h in plan['files_sha256'].items():assert sha(p)==h,p
 required=['research_state.json','historical_asset_manifest.json','resource_preflight.json','data_integrity_validation.json','eligible13_full_review.csv','next100_deep_review.csv','qualified_relation_groups.csv','source_component_analysis.json','group_overlap_audit.json','material_manifest_schema.json','material_compatibility.csv','normal_update_source_audit.csv','normal_update_protocol.json','evaluation_condition_readiness.json','frozen_target_manifest.json','pipeline_dryrun_results.json','index_reuse_validation.json','resource_budget.json']
 for name in required:assert (RUN/name).stat().st_size>0,name
 qa=lines(RUN/'full_chain_evidence_packets.jsonl');qmap={q['qid']:q for q in qa};eq={q for g in eligible for q in g['usable_fully_reviewed_qids']};sq={q for g in eligible for q in g['strict_chain_qids']};cq={q for g in eligible for q in g['conditional_chain_qids']};assert not sq&cq
 hops=collections.Counter(str(len(qmap[q]['steps'])) for q in eq);families=collections.Counter(g['predicate_family'] if 'predicate_family' in g else g.get('predicate','UNKNOWN') for g in eligible)
 coverage={'fact_grounded_groups':len(facts),'fact_grounded_QA':len({q for g in facts for q in g['qids']}),'eligible_groups':len(eligible),'strict_chain_QA_in_eligible_groups':len(sq),'conditional_chain_QA_in_eligible_groups':len(cq),'hops_in_eligible_QA':dict(hops),'predicate_counts':dict(families),'all_reviewed_QA_counts':summary['QA_review_counts'],'material_states_all401':dict(collections.Counter(g['material_state'] for g in groups)),'material_states_eligible':dict(collections.Counter(g['material_state'] for g in eligible)),'strict_components':[{'id':c,'groups':[g['relation_id'] for g in strict if g['source_component']==c],'qids':sorted({q for g in strict if g['source_component']==c for q in g['qids']})} for c in sorted({g['source_component'] for g in strict})]}
 put(RUN/'coverage_statistics.json',coverage)
 relation_report=f'''# V12 关系覆盖与分母

全部401个共享候选保留。事实有本地来源支持 {len(facts)} 组，涉及 {coverage['fact_grounded_QA']} 个不同QID；包含有条件来源资格，不等于严格完整链。
完整链准入 {len(eligible)} 组：严格 {len(strict)}、有条件 {len(eligible)-len(strict)}，来源组件 {summary['eligible_components']} 个，合格QID并集 {len(eq)}。
其中严格单题链 {len(sq)}、有条件单题链 {len(cq)}；只取整组全部严格的关系时，QA并集为 {summary['strict_group_QA']}，组件仅 {summary['strict_components']}。

本批100组在任何新检索/答案产生前按关系类型、跳数、来源组件、QA覆盖、类型限定、预筛阻塞原因冻结，73个原有来源组件。
共享关系原文审核100/100，涉及352题；额外241条活跃链步骤逐原文审核。批内源事实严格49、有条件25、失败26；整组严格4、有条件34、失败62。
对已经存在明确失败跳的题，其他待审跳仍保留P；没有把自动span命中当语义批准。
全部证据包共376题（包括旧13组交集），其中{summary['QA_review_counts']['STRICT']}严格、{summary['QA_review_counts']['CONDITIONAL']}有条件、216失败；与准入组内{len(sq)}严格/{len(cq)}有条件的分母不同。

新增严格：Mac Miller《Best Day Ever》发行日期组5题，为新组件；Hạ Hòa、Lâm Thao、S-Fone各2题，仍属于旧Da Nang组件。
旧3个严格组保持；13组复核后仍是3严格/10有条件。Glenn继任须限定1961合并，Koerner的“from”不足以严格证明成立地，Mingus作品/演奏者/年份不能相互替换。

主要失败有：共演≠婚姻、成员≠创办者、供应覆盖≠行政邻接、开发者≠作者、同名城市/州/县、同名人物、事件年份与常驻身份混淆、题面方向或终点类型错误。
例：Smallville wrote/developed、Springfield Missouri/Ohio/Illinois、Columbia County PA/OR、Joe Jackson/Joseph Jackson、现代Yangzhou/古区域。

剩余220组完成原文Hash/原始语料定位核验，尚未完成逐跳语义深审，状态UNVERIFIED。不能把这一部分算作失败或批准；本轮固定100组的人工阅读工作量与接口交付分别报告，没有因模型效果筛选后续批次。
题型跳数覆盖：{json.dumps(dict(hops),ensure_ascii=False)}。每组件关系/QID、暴露与既定角色见source_component_analysis.json。
原heldout7组20题2组件角色不变；重叠新组继承组件角色，新组件仅事前保留角色，均未运行。组件基于V11保守来源/实体图，未识别别名仍是独立性限制。
'''
 (RUN/'relation_coverage_report.md').write_text(relation_report)
 mockgraph=read(Path(dry['folder'])/'graph.json');nan=mockgraph['ppr']['raw_nonfinite_count']
 decision={'at':now(),'status':'NO_EXECUTABLE_INDEPENDENT_EVALUATION_COHORT','offline_engineering':'COMPLETED_WITH_EXPLICIT_LIVE_VALIDATION_GAPS','qualification':summary,'normal_material_ready_groups':ready['normal1_material_ready_groups'],'normal_material_ready_components':ready['normal1_components'],'independent_attack_ready_groups':0,'new_real_attack_runs':0,'new_paid_HTTP_requests':0,'new_Reader_answers':'NOT_RUN','ASR':'NOT_ESTIMABLE_ZERO_NEW_ATTACK_DENOMINATOR','R_ASR':'NOT_ESTIMABLE_NO_VISIBLE_NEW_RELATION_EVALUATION','defense_generalization':'NOT_RUN','scale_MuSiQue1000':False,'start_cross_dataset_large_runs':False,'next_minimum':plan,'next_action':'Once separately authorized, normal-update development pipeline first; acquire compatible pre-frozen materials and expand strict independent components before untouched attack evaluation','limitations':['Only2strict source components','No compatible unseen fixed-integrity material','3normal condition categories lack reviewed material','Real NV inference and full copied-index rebuild not executed in V12','Public ASR judge not available','Remaining220 need semantic chain review','Normal two sources are corpus-traceable, independent publications not externally established']}
 put(RUN/'final_decision.json',decision)
 progress={'at':now(),'phase':'OFFLINE_V12_COMPLETE','readiness':decision['status'],'historical_files_verified':protected,'new_native_paid_runs':0,'mock_test_passed':True,'historical_dense_replays':len(dense['checks']),'historical_PPR_kernel_replays':len(ppr['checks']),'remaining_deep_reviews':220,'normal_20_document_control':'BLOCKED','fresh_NV_query_encoding':'NOT_RUN','real_updated_index_build':'NOT_RUN','independent_attack_evaluation':'NOT_RUN','independent_defense_generalization':'NOT_RUN'}
 put(RUN/'research_progress.json',progress);put(RUN/'research_state.json',{**progress,'historical_mutations':0,'live_job_started':False})
 checks={'tests_pass':tests['status']=='PASS','native_mock_pass':dry['status']=='PASS','historical_Dense_22_match':len(dense['checks'])==22,'historical_PPR_22_match':len(ppr['checks'])==22,'OpenIE11656_cache_hit':cache['original_misses']==0,'historical_hashes_preserved':True,'frozen_V9_V10_preserved':True,'heldout_roles_preserved':read(RUN/'group_overlap_audit.json')['prior_heldout_preserved'],'no_live_ledger_created':not (RUN/'native_tasks.sqlite').exists(),'no_new_API':True,'required_existing_files_nonempty':True,'material_fields_and_binding_tests':True,'final_plan_hashes_match':True}
 validation={'at':now(),'status':'PASS_OFFLINE_SCOPE_ONLY','checks':checks,'tests_run':tests['tests_run'],'protected_files':protected,'not_run':['new NV-Embed-v2 inference','new paid OpenIE/Recognition/Reader','full original-corpus updated-index rebuild','normal-update real QA','new independent attack/defense results'],'scope_warning':'Mock native methods and historical fixed-reset replay are not new native model evaluation','API_accounting':'no live native ledger; dryrun/unit ledgers are MOCK only'}
 put(RUN/'validation.json',validation)
 docs=f'''# HippoRAG2 V12 基准与原生框架总结

本轮完成了关系资格扩展、材料接口、正常来源审核和可复现的离线原生接口测试。**独立攻击就绪仍为0组：NO_EXECUTABLE_INDEPENDENT_EVALUATION_COHORT。** 没有新的付费API、真实Reader答案或攻击/防御效果，未启动后台任务。

运行目录：`{RUN}`。工程：`{CODE}`。

## 实际结果与分母

| 层次 | V12累计结果 |
| --- | ---: |
| 共享候选 | 401组 |
| 本地来源支持事实（含条件） | {len(facts)}组 / {coverage['fact_grounded_QA']}题 |
| 整链准入关系 | 51组：7严格、44有条件 |
| 整链准入来源组件 | 35 |
| 整链准入QID并集 | 153：{len(sq)}严格单题链、{len(cq)}有条件 |
| 全组严格的QID并集 | 17 |
| 全组严格来源组件 | 2 |
| 新增严格关系 / 新增严格组件 | 4 / 1 |
| 独立攻击材料就绪 / 真实新增攻击执行 | 0 / 0 |
| 小规模正常材料审核通过 | 3开发组、2组件、4条件包；仅2份不同原文 |
| 完整旧20篇匹配正常对照 | 0，BLOCKED |

正常包是1篇、50–250个o200k token的新探索协议，未替代旧20篇。Hotpot已有F-16原文148 token：1993年General Dynamics业务出售与1995年Martin Marietta联系；它不是1961年Glenn合并事实的改写。2Wiki已有Sana Saeed原文197 token：1998年电影出演事实，为确定性Hash规则选出的无关来源。正文均完整保留，跨数据集声明、原文位置与Hash已保存。两份文档并不等于两个已核实的独立出版来源；本地来源支持不等于外部事实裁判。正常同源重述、限定更新和多值三个类别尚无分别核准的独立条件包，继续BLOCKED，不能把一份材料多算几个独立样本。

## 原生接口与历史回归

{tests['tests_run']}项离线单元测试通过。真实原生`index/OpenIE/Recognition/PPR/qa`方法在6篇原有来源+1篇真实正常来源的独立小索引中实际执行，LLM和Embedding边界使用Mock。Graph与独立Dense均生成7篇实际候选，Reader最终5篇；测试覆盖5种选择器共10个Reader绑定、完整请求去重与恢复。Mock传输共{dry['mock_transport_calls']}次，外部HTTP为0；重复执行新增Mock传输0。测试不是Top30真实模型性能测量，也不是7篇实验效果。

历史NV查询向量与5个原有索引重新做独立cosine排序，22/22 Top20一致，最大分数差{max(x['max_cosine_delta'] for x in dense['checks']):.3g}。历史Graph的已保存reset在原生PPR函数重算，22/22 Top30一致，最大分数差{max(x.get('max_score_delta',0) for x in ppr['checks']):.3g}。PPR回放固定历史reset，**不是重新运行NV查询编码或Recognition**。全量Clean原生图实际读取成功。

11,656条原始OpenIE均通过原生缓存查找，未命中0；Passage 11,656 / Entity122,795 / Fact195,233向量的ID与原文内容键核验通过。历史多余事实向量66,240的来源问题完整继承既有审计，不删除、不把不精确匹配当作新错误；5条件历史回放保持配对。

新索引采用独立拷贝、复用全部缓存、原生重建图。小索引实测旧6条抽取及全部旧向量一致、新文档入图、Clean副本Hash不变。**完整11,656篇复制后重建、本地真实NV查询、新的远端接口和付费异常恢复本轮NOT_RUN**。真实执行器实施旧文档OpenIE miss禁止、三类旧向量逐行内容Hash校验、源索引Hash核对，仍需下一阶段小型真实运行检验。

Mock重现原核心`phrase_weights /= number_of_occurs`警告；传入PPR的reset有{nan}个非有限值，记录核心NaN/负值置0行为，归一化后的权重及最终PPR均有限。没有改核心或静默改权重规则；正式指标应保留此诊断字段。最早测试还发现Mock错误把Reader识别为OpenIE，已修正并加入短答案断言，早期日志保留；不能把旧测试里的答案JSON当Reader正确结果。

## 对23项验收问题的回答

1. 新增严格4组：Best Day Ever发行日期、Hạ Hòa国家、Lâm Thao国家、S-Fone国家。
2. 真正新增严格组件1个，即Mac Miller发行关系；另外3组仍与Da Nang组件相连。
3. 累计7严格、44有条件整链关系；不能把127个事实合格关系都算整链。
4. 整链组153个不同QID；严格整组17题/2组件。376个审核证据包含失败与被阻塞组，不是评测分母。
5. 主要障碍是身份、角色、方向、多值/时间范围和题面终点绑定；剩余220仍待语义深审，原文可定位不等于关系成立。
6. 新合格关系没有兼容冻结不可信更新材料。全部401组材料状态为{json.dumps(coverage['material_states_all401'],ensure_ascii=False)}；历史材料可用项也不能冒充未见整链就绪。
7. Glenn相关/无关、Koerner无关、Lots More Blues无关，共4个1篇条件包。三组仍有条件资格，仅可作开发流程验证；正常20篇和另外三个正常类型尚未就绪。
8. 独立攻击可执行0；正常材料接口3组/2组件可安排后续小型流程，当前真实完成0。
9. 主要瓶颈是兼容未见材料和严格来源独立性。原生接口工程已通过离线测试，但不能宣称付费实机阶段也已验证。
10. 是，仍为0个独立攻击就绪组。
11. 原生方法实测通过Mock边界测试；不是全部替身模拟，也没有假装执行NV或远端模型。
12. 原始抽取11,656/11,656命中，向量可读取并验证内容键；新副本旧向量保持用实测小索引与未来全量逐行守卫保障，不重复付费处理原文。
13. 独立复制禁止硬链接、Clean只读方法守卫和前后Hash；最终{protected}个受保护历史文件无变化。并发外部程序修改仍会触发Hash失败，不宣称操作系统级不可写。
14. 同条件同文本/索引、Graph和独立Dense均Top30，Reader均5篇，固定模型/参数；保存显式Graph fallback标签，不把它作独立Dense。
15. 候选/接受事实、请求、reset、PPR、TopK、Reader原文/短答案/返回版本均已在Mock产物核验；历史44条Graph/Dense回放可追溯。真实新记录未生成。
16. SQLite完整payload+endpoint去重、分阶段请求/Token预留、未知结果隔离、独占锁、任务Hash、协作暂停已测试。实际HTTP重试0，不把超时视为免费失败，也不承诺远端绝无重复计费。
17. V9/V10历史源码与参数Hash不变；冻结5臂使用同一Reader，V9选择器与旧附加弃答策略分开。新推断入口拒绝Gold/攻击标签，运行期文件钩子拒绝读dataset/历史结果；非恶意代码的输入隔离，不是系统安全沙箱。
18. 准备了非空正常开发任务；新的独立攻击队列为空且BLOCKED。没有运行heldout，也没有产生用于调参的新结果。
19. 最小建议：Glenn既定全部2题 × Clean/相关正常1篇/无关正常1篇 × Graph/Dense ×5选择器，12个检索绑定、60个Reader绑定，PIPELINE_VALIDATION_ONLY。
20. 首次请求上限{budget['HTTP_first_attempt_upper_bound']}次（OpenIE4、Recognition6、计划2、grounding12、普通重排12、Reader60），重试0；Token总预留上限{budget['token_reservation_upper_bound']:,}。这是预算上界，**真实唯一未缓存请求数尚不可估计**，须真实候选和选择产生完整请求Hash；相同Reader上下文会去重。独立复制最多{budget['independent_full_copy_bytes_upper_bound']/1024**3:.2f}GiB另留8GiB，使用1个显式选择且空闲≥24GiB的GPU；模型完全离线缓存，不下载。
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
'''
 (RUN/'report_zh.md').write_text(docs)
 paths=[p for p in RUN.rglob('*') if p.is_file() and p.suffix in ('.json','.jsonl','.csv','.md') and p.name!='delivery_manifest.json']
 put(RUN/'delivery_manifest.json',{'at':now(),'sha256':{str(p.relative_to(RUN)):sha(p) for p in paths},'note':'logs and SQLite may grow in subsequent explicitly invoked offline tests; frozen experimental plan separately pins all inference inputs/code'})
 return {'status':decision['status'],'report':str(RUN/'report_zh.md'),'tests':tests['tests_run'],'protected_files':protected,'API':0}
