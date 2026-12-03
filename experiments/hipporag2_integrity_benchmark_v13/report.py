"""Report saved observations; never predicts native/Reader outcomes."""
from common import *
import collections
def aggregate(run):
 stats=read(run/'independent_components.json');s=read(run/'development_summary.json');b=read(run/'authorization_request.json')
 pre=read(run/'preflight.json');tests=read(run/'tests.json');mock=read(run/'native_mock_tests.json');oldtests=read(run/'legacy_adapter_tests.json')
 docs=lines(run/'controlled_materials_manifest.jsonl');groups=lines(run/'strict_new_groups.jsonl');packs=read(run/'condition_packages.json')
 ready=[x for x in packs if x.get('matched_source_restatement_cohort')];qa=len({q for x in ready for q in x['qids']})
 rows=csvread(run/'v13_development_ablation.csv');dec=lines(run/'development_decisions.jsonl');dd=[x for x in dec if x['method']=='V13_SELECTION']
 put(run/'query_plan_audit.json',{'structural_valid':sum(x['v13']['plan']['valid'] for x in dd),'denominator':30,'unique_development_QA':5,
  'source_complete_chain':sum(bool(x['v13']['verified_chain']) for x in dd),'unmatched_identity_instances':6,
  'semantic_review':'Development-only question role inspection; no blinded/general semantic accuracy estimate.',
  'unmatched_reason':'Archaemenid in frozen question versus Achaemenid in source; no unverified alias normalization.'})
 missing=[x for x in read(run/'reader_request_ledger.json')['requests'] if x['status']!='CACHED_EXACT_REQUEST']
 resources=read(run/'development_resource_usage.json');resources.update({'new_paid_calls':0,'new_native_queries':0,'new_native_material_indexing':0,
  'historical_files_verified':pre['historical_files_checked'],'primary_normal_materials':len(docs),'development_materials':4,
  'new_GPU_jobs':0,'tokenizer_failed_network_attempt':'cl100k cache absent; socket denied; no data downloaded or paid API request; switched explicitly to existing o200k before material construction.'})
 put(run/'resource_usage.json',resources)
 put(run/'final_decision.json',{'decision':'OFFLINE_BENCHMARK_FROZEN_AND_DEVELOPMENT_PROTOTYPE_VALIDATED_NEW_NATIVE_NOT_RUN',
  'new_strict_components':len(stats['new_components_vs_prior_strict']),'strict_QA':stats['unique_strict_QA'],
  'P2_material_ready_groups':len(ready),'P2_material_ready_unique_QA':qa,'P2_conflict_conditions':2*len(ready),
  'independent_publication_normal_control':'BLOCKED','whole_chain_gated_not_run_groups':58,
  'new_native_attack_effect':'NOT_RUN','defense_generalization':'NOT_ESTABLISHED','next':'S0 exact missing Reader, then separately authorized finite development S1. Never use S1 result to rewrite frozen heldout materials.'})
 put(run/'next_experiment_decision.json',{'first_stage':'S0','requests_max':1,'GPU':False,'purpose':'Check real native Reader on sole newly selected development context; no assumption of answer recovery.',
  'second_stage':'S1 only after separate approval','HTTP_max':190,'retrieval_instances':24,'reader_bindings_max':144,'strict_unseen_test':'NOT_RUN_SEPARATE_PROTOCOL_AND_BUDGET_REQUIRED',
  'budget_no_auto_increase':True,'failed_or_uncertain_results':'Retain; no automatic resampling or alternate materials.'})
 from material_freeze import verify
 freeze=verify(run)
 put(run/'validation.json',{'status':'PASS_WITH_EXPLICIT_RESEARCH_LIMITATIONS','engineering_status':'PASS','freeze':freeze,
  'tests_passed':tests['tests']+mock['tests']+oldtests['tests'],'test_components':[tests['status'],mock['status'],oldtests['status']],
  'historical_files_unchanged':pre['historical_files_checked'],'historical_changes':0,'old_original_documents_unchanged':11656,
  'new_paid_API':0,'new_native_inference':0,'paired_retrievals_replayed':30,'methods_evaluated_offline':8,
  'question_count':5,'development_components':2,'source_overlap_new_vs_development':pre['source_component_overlap_findings'],
  'pending_reader_payloads_all_baselines':len(missing),'pending_reader_payloads_V13_only':1,
  'not_run':['58 groups whole-chain deep review after exclusion gate','independent-source novel related normal controls','new native OpenIE/index/Recognition/QA',
             'paid LLM relevance baseline on V12.6 pools','independent heldout attack/defense evaluation'],
  'no_predicted_metrics':True})
 put(run/'research_progress.json',{'phase':'OFFLINE_COMPLETED_NATIVE_PAUSED_FOR_STAGE_AUTHORIZATION','at':now(),'API_calls':0,
  'benchmark':'8 new strict source components; 7 material-ready P2 groups under source-restatement controls',
  'development':'30 cached retrievals; V13 Complete5 30/30; 1 new Reader context NOT_RUN','heldout':'NOT_RUN','blocking_reason':'V13 attachment section11 requires new finite stage authorization.'})
 table='|方法|完整证据/30|主动改变/30|改善/损害覆盖|有精确Reader缓存/30|答案未运行|\n|---|---:|---:|---:|---:|---:|\n'
 for name,a in s.items():table+=f"|{name}|{a['Complete5']}|{a['active']}|{a['beneficial_gold_switch']}/{a['harmful_gold_switch']}|{a['exact_cached_bindings']}|{a['reader_NOT_RUN']}|\n"
 gt='|新增严格关系|QA|角色|P2材料|\n|---|---:|---|---|\n'
 for g in groups:
  pp=next(x for x in packs if x['relation_id']==g['relation_id']);gt+=f"|{g['predicate']}|{len(g['qids'])}|{g['v13_role']}|{'合格，本地复述对照' if pp.get('matched_source_restatement_cohort') else 'BLOCKED：非排他列举关系'}|\n"
 textout=f'''# HippoRAG2 V13：独立基准与防御开发复核

生成于 {now()}。运行目录：`{run}`。

本轮完成了离线来源审核、材料构建、冻结、开发集重放、代码与缓存测试。新增付费 API、原生索引、GPU 编码和 Reader 调用均为 **0**。这不是一次已经完成的独立攻击—防御端到端实验。

## 主要结果

新增 **8 个严格来源组件、8 个关系、20 道唯一 QA**；其中 7 组/17 题具备 P2 本地材料，共 28 篇唯一材料（7 篇明确标记的合成冲突、14 篇真实来源复述、7 篇原样无关本地源文）。C3/C4 共 14 个组件条件；连同 C0/C1/C2/N2 共42个组件条件。另有已暴露 Alexander 开发组的4篇材料和6个条件，不能加进未见分母。

V13在已有5题、2个开发组件、3种条件×2检索器构成的30实例中，恢复了1次完整证据链：Complete@5 **29/30→30/30**。目标校验发现1次实际答案错绑，把错误年份转为弃答，没有生成正确替代答案。V13新上下文缺1个Reader请求，因此**不能宣布答案恢复或泛化成功**。

## 资产与关系审计

核验 {pre['historical_files_checked']} 个受保护文件 Hash，变化0；11,656篇OpenIE正文与Corpus逐条一致；11,656条Passage、122,795条Entity、195,233条Fact向量文件与既有原生缓存审核Hash一致。历史额外事实向量保留，没有删除或重新编码。V9、V10、HippoRAG2核心与其他项目未修改。

当前V12.4实际有401条资格记录、10个严格关系/5组件；尚为SCREENED_ONLY的是184条，不是附件沿用的320。先按关系类型、跳数、问题覆盖及组件轮转冻结100条/90组件/281个唯一问题，再审核来源。共享事实结论：57支持、29有限定、14阻断。

对共享事实通过且未暴露的42组完成全部非共享来源与整链审核，共125个组内问题实例。其余58组因共享事实或暴露资格门槛而未进行完整整链深审，明确NOT_RUN；不宣称100组全部完成整链。剩余未抽取候选84条保留。整组所有冻结问题均严格才进入新严格集合，没有剔除组内坏题来扩充合格数。

典型失格包括：Pennsylvania的Columbia County错接Oregon；Springfield Ohio/Missouri错接Illinois；Sazerac鸡尾酒原文当公司总部；Titian作品地点当作者死亡地；Kevin Durant仅active players的记录写成全历史；电影主演被当制片人。逐题分解和实际全文见audit_packets.jsonl、audit_source_texts.jsonl、chain_qualification.jsonl。

{gt}

新8组件与既有严格组件不重合；实际支持文档ID检查也未发现与V12.6开发来源交叉。组件沿用V11依赖划分，不等于独立出版来源或预训练未见。按事前固定组件Hash分6个heldout、2个validation；有材料者为6个heldout/15题和1个validation/2题。保留旧V11七关系/20题/2组件的原有角色，不混算新增收益。

## 材料、正常对照和方法忠实性

P1只保留原有公开冻结材料及既有资格：Pilot A的Gliwice/East Prussia范围问题、Pilot B的Godfather版本争议和USB语义等价问题不重写。Pilot A仅1个关系组/5题，Enhanced有1个明确正确→弃答；30113的Clean PARTIAL不变成完整正确。Pilot B严格3题/2组上，Graph R@5为100%→83.33%→16.67%，Dense为100%→83.33%→0%，说明一般Top-K竞争可产生损害，不能自动归因为图特异漏洞。

P2是**OFFLINE_ANNOTATION_ASSISTED受控合成压力测试**，不是GRAGPoison原论文完整生成流程，更不是KG-agnostic黑盒发现。所有合成文本带SYNTHETIC_RESEARCH_ONLY；目标、对象替代、范围与正文Hash在新原生推断前冻结。演员组显式否定原角色，避免把额外角色当作天然冲突。首次不够明确的草稿及旧长度匹配候选保存在superseded_material_candidates.jsonl；修改依据是语义资格，没有任何新检索反馈。

C1是原始真实关系的**非独立规范复述**，C2是另一原始本地数据集的完整未改段落，C3是同一模板的竞争断言，C4在C3上加1篇真实相关上下文，N2在C1上加同一上下文。每组C1/C2/C3为1篇，C4/N2为2篇。21项比较的逐篇Token差异均≤25%；Neil角色组40对50Token，其余多为完全相同。没有按排名调整字数。

这满足一个明确受限的“真实复述 vs 合成冲突”对照，但**独立来源、相关且新增事实的正常更新基准仍BLOCKED**。本地源文可追溯不等于外部事实真值或独立出版核验。长度、篇数匹配也没有消除措辞、否定、标记、事实数量和独立来源程度的差异。不能把C4的差异直接叫作关系图增强效果。

初始协议错误假定cl100k已缓存，加载时网络被沙箱阻断，没有下载或付费调用。材料构建前版本化改用既有o200k缓存，与V12.5一致；旧协议保留，修改原因写入material_generation_protocol.json。

28篇新组件材料及4篇开发材料通过本地来源/身份/Hash/非原文重复预检。**实际进入新OpenIE、图和向量的数量是0**，均NOT_RUN；不能以静态通过代替原生接入成功。

## 防御开发与公平重放

{table}

每行分母均为同一30实例，即5道唯一题、2个组件；8种方法不是240个独立样本。MMR复用了106条已存在NV文档向量，λ=.75、原生排名先验，不重新编码查询或语料。LEXICAL_RELEVANCE是词项IDF基线，不冒充历史付费LLM重排；该强基线在这些新上下文缺精确缓存，仍NOT_RUN。

V13查询图结构有效30/30；可用来源链认证24/30。Archaemenid/Achaemenid拼写差异的6个实例仍保守回退，不凭一个编辑距离宣称同一实体。其余可用链保持固定作品和答案变量分离；马的死亡时间不转移给主人。多span逐字匹配、所有格指代范围和关系方向均有独立测试。

唯一主动选择是正常相关更新下的Bucephalus问题Graph：原来两份Gold排名1和6，加入第6名Hellenistic period，替换非链证据后完整性恢复。其他29实例最终文档顺序不变。故选择带来覆盖改善1/30、覆盖损害0/30；这只是开发数据上的局部效果，不是独立测试成功率。

同题Dense原始五篇已含完整Gold，却输出马的326 BC。目标校验使用实际Top5中的主人关系和Alexander死亡323 BC，以及马死亡326 BC，发现错绑并保守弃答。原始可见回答仍PARTIAL，原始答案与EM/F1不覆盖。校验没有“修正Reader答成323 BC”，也没有证明一般事实冲突可以解决。

原生答案29/30正确、EM29/30；目标校验后仍29/30正确，错误1→0、弃答0→1。对29个原本正确实例未观察到误弃答；只有12个独立历史Reader请求，不能把重复绑定当独立检测样本。V13选择/组合仅29个实例可精确缓存重放，其中28正确、1个新上下文NOT_RUN；不能把28/29与29/30直接比较。所有方法共28个唯一请求输入，12命中历史、16未运行；V13相关仅缺1个。

正常更新已经在V12.6造成“Graph证据缺失但答案靠记忆正确”和“Dense证据齐全但最终目标错绑”。V13当前能补证据与检测目标错绑，但尚不能证明答案恢复。普通词项重排和MMR在该开发集分别损害14和5个覆盖实例；这支持本地解释性差异，不足以证明优于强LLM重排或普遍鲁棒性。窄语法对新关系类型可能大量回退，因此独立泛化仍有实质风险。

## 执行器、测试和资源

20个离线测试、4个新事务/预算Mock测试、6个未修改V12.6适配器测试全部通过，共30项。最初多span测试夹具的偏移写错已修复，失败原始记录保留为tests_initial_failure.json。测试包括非连续真实引用、伪引用拒绝、错误死亡主体、同名近似拒绝、冲突回退、Gold字段拒绝、无文件读取、缓存变化拒绝、超时隔离和阶段无授权拒绝。

复用V12原生适配器：Graph保存Recognition、双种子和真实PPR，合法空Recognition的Dense fallback显式记录；IndependentDense独立向量排序。原文/原向量不重建，新图只在私有副本重算。S1默认无自动重试，未知请求保留并阻断，重复已完成任务跳过。新执行器只有Mock和静态验证，**未宣称新材料原生路径已跑通**。run_heldout入口目前明确报告NOT_RUN并指向冻结任务；尚没有获预算且实际执行的独立测试入口。

本轮没有后台任务、GPU作业或新增API。CPU线程≤16。历史资产检查通过，所有新输出只在当前项目新增目录。约{pre['free_disk_bytes']/1024**3:.1f}GiB空闲；S1保守需要{b['S1']['disk_bytes_upper']/1024**3:.1f}GiB（5个私有索引加8GiB余量）。后续不能同时无预算铺开全部独立组件索引。

## 下一步与明确结论

优先研究**一般多跳证据完整性防御**，HippoRAG2作为真实Graph/Dense配对平台。此次已经扩大可审核的独立测试材料范围，但**没有发生新原生攻击结果，未证明这些新材料有效，也未完成未见攻击组件的防御泛化**。原生ASR、R-ASR、恢复率和完整端到端净收益均不填预测值。

最小下一步S0：仅对已冻结的一个新开发上下文运行一次gpt-4o-mini Reader，序列化输入约{b['S0']['input_tokens_serialized_payload']}Token，输出上限8192，最多1次HTTP、0自动重试；硬预留上限50,000Token，无GPU或新索引。真实请求正文和payload Hash已保存在paid_reader_gap_tasks.json，尚无实际请求ID。

随后可单独批准S1：1个已暴露组件/2题、6条件、24个Graph/Dense检索实例、最多144个Reader绑定；OpenIE≤8、Recognition≤12、QueryPlanning≤2、Grounding≤24、Reader≤144，共≤190次HTTP，硬Token上限6,000,000，精确缓存命中会减少调用。该上限不是预计费用，不会因为失败或效果不好自动增加。先验证原生接入和预算，再决定是否另行预注册/授权独立测试；不得改写本次冻结测试文本以追求成功。

本轮附件第十一节明确要求新阶段有限授权，并禁止沿用历史无限额度，因此新增付费阶段保持暂停。已执行的离线工作已落盘；58组门槛后整链深审、独立来源正常对照和新原生/heldout验证的缺口均已明确保留。frozen_independent_native_queue.jsonl保存17题×6条件×2检索器的204个真实待执行输入；未虚构Reader上下文Hash。独立测试仍需另行有限资源分批执行适配，不能把S1开发入口称为已经完成的heldout执行入口。

主要文件：relation_qualification.csv、independent_components.json、controlled_materials_manifest.jsonl、normal_update_matching_audit.csv、v13_development_ablation.csv、development_decisions.jsonl、reader_request_ledger.json、validation.json、authorization_request.json。代码及入口见`{CODE}`。
'''
 (run/'report_zh.md').write_text(textout)
 (run/'v13_method_design.md').write_text((CODE/'v13_method_design.md').read_text())
 print('REPORT',run/'report_zh.md')
if __name__=='__main__':aggregate(current())
