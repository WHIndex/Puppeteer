import collections,csv,json,shutil,subprocess
from pathlib import Path
from common import *

def run(out):
 bench=out/'benchmark';defense=out/'defense';s=read(bench/'summary.json');rows=list(csv.DictReader((defense/'selector_ablation.csv').open()));summary=list(csv.DictReader((defense/'summary.csv').open()))
 legacy=list(csv.DictReader((bench/'legacy_28_groups_audit.csv').open()));groups=lines(bench/'musique1000_relation_groups.jsonl');split=read(bench/'development_validation_test_split.json');cost=read(defense/'resource_measurement.json')
 gaps=[]
 for g in groups:
  for x in g['occurrences']:
   if x['evidence_status']!='UNVERIFIED':reason='VERIFIED'
   elif not x['subject']:reason='NATURAL_QUESTION_NEEDS_SEMANTIC_REVIEW'
   elif x['predicate'] not in ['born_in','directed_by','written_by','headquartered_in','spouse']:reason='RELATION_RULE_NOT_IMPLEMENTED'
   elif x['object'] not in norm(x['source_text']):reason='OBJECT_LITERAL_ABSENT_ALIAS_OR_BAD_SOURCE'
   elif x['subject'] not in norm(x['source_text']):reason='SUBJECT_LITERAL_ABSENT_ALIAS_OR_BAD_SOURCE'
   else:reason='NO_VERIFIED_DIRECTIONAL_RELATION_SPAN'
   gaps.append({'relation_id':g['relation_id'],'qid':x['qid'],'step_index':x['step_index'],'reason':reason})
 csvout(bench/'validation_gap_audit.csv',gaps);dump(bench/'validation_gap_counts.json',dict(collections.Counter(x['reason'] for x in gaps)))
 # Existing Dense Reader audit; all 22 are already complete, so future remaining cost is zero.
 requests=lines(OLD/'frozen_dense_reader_requests.jsonl');reader=lines(OLD/'dense_reader_results.jsonl');namespace=read(OLD/'dense_reader_runtime_status.json')['ledger']['endpoint_fingerprint']
 assert len(requests)==len(reader)==22
 checks=[x['payload']['model']=='gpt-4o-mini' and x['payload']['temperature']==0 and len(x['doc_ids'])==5 and digest(namespace+json.dumps(x['payload'],sort_keys=True))==x['request_key'] for x in requests]
 assert all(checks) and all(x['status'].startswith('COMPLETED') and x['raw_response'] for x in reader)
 dump(out/'existing_dense_reader_validation.json',{'completed':22,'missing':0,'request_model':'gpt-4o-mini','full_request_hash_and_config_checks_pass':all(checks),
  'server_response_model_identifiers':sorted({x['model_actual'] for x in reader}),'remaining_request_budget':0,'this_run_new_API':0,
  'zero_cost_status_command':'/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_evidence_integrity_defense/run_dense_reader.py --output '+str(OLD)})
 # Verify the exact official records referenced by the historical material audit.
 refs=lines(PRIOR/'frozen_material_references.jsonl');material_files={x['source_path']:read(x['source_path']) for x in refs}
 refchecks=[digest(json.dumps(material_files[x['source_path']][x['json_array_index']],ensure_ascii=False,sort_keys=True))==x['record_sha256'] for x in refs];assert all(refchecks)
 core=read(A/'environment.json');corechecks={p:sha(ROOT/p)==v for p,v in core['source_sha256'].items()};assert all(corechecks.values())
 oechecks={c:sha(B/'conditions'/c/'index/openie_results_ner_gpt-4o-mini.json')==read(B/'conditions'/c/'index_manifest.json')['file_hashes']['openie_results_ner_gpt-4o-mini.json'] for c in ['clean','g998_injection','g998_enhanced','g734582_injection','g734582_enhanced']};assert all(oechecks.values())
 sourcechecks={p:sha(p)==v for p,v in read(out/'preflight.json')['input_sha256'].items()};assert all(sourcechecks.values())
 assets=[]
 for dataset in ['2wikimultihopqa','hotpotqa']:
  qa=ROOT/'reproduce/dataset'/(dataset+'.json');cor=ROOT/'reproduce/dataset'/(dataset+'_corpus.json');q=read(qa);docs=read(cor)
  files=list((ROOT/'outputs'/dataset).rglob('*.parquet'));graphs=list((ROOT/'outputs'/dataset).rglob('graph.pickle'));oes=list((ROOT/'outputs'/dataset).glob('openie_results*.json'))
  assets.append({'dataset':dataset,'QA':len(q),'unique_QID':len({x['_id'] for x in q}),'corpus':len(docs),'qa_path':str(qa),'qa_sha256':sha(qa),'corpus_path':str(cor),'corpus_sha256':sha(cor),
   'vector_files':[{'path':str(p),'bytes':p.stat().st_size} for p in files],'graph_paths':[str(p) for p in graphs],'openie_paths':[str(p) for p in oes],
   'native_compatibility':'NOT_RUN; file existence is not a native compatibility test'})
 dump(bench/'data_assets.json',assets)
 (bench/'data_assets_2wiki_hotpot.md').write_text('# 数据资产只读核验\n\n'+''.join(f"- {a['dataset']}：{a['QA']}个QA（唯一{a['unique_QID']}），{a['corpus']}篇语料；{len(a['vector_files'])}个向量文件，{len(a['graph_paths'])}个图，{len(a['openie_paths'])}个OpenIE文件。QA：`{a['qa_path']}`；Corpus：`{a['corpus_path']}`。\n" for a in assets)+'\n完整路径、SHA和文件大小见data_assets.json。Hotpot此路径未找到Passage/Entity/Fact parquet，不意味着其他路径一定不存在；迁移前需定位对应模型缓存并验证。未新建索引、未下载模型。\n')
 official_eligible=[x for x in legacy if x['status']=='ELIGIBLE'];caveats=[x for x in legacy if x['status']=='ELIGIBLE_WITH_CAVEATS']
 inventory=f'''# 攻击基线清单

本MuSiQue/HippoRAG2基准已完成原生端到端的公开方法为 **1种：GRAGPoison**。Injection和Enhanced是同一方法的条件。

- 版本：官方源码commit `{core['official_commit']}`，冻结文件SHA见source_validation.json。
- 28个名义组均有可追溯记录，但严格事实/材料绑定通过{len(official_eligible)}组，另{len(caveats)}组带限定条件；可追溯不等于事实合格。
- 严格组：{[x['group_id'] for x in official_eligible]}；带限定组：{[x['group_id'] for x in caveats]}。
- Pilot B：998、734582完成C/I/E；Injection无明确新增答案失效；Enhanced各有一题确认失效，USB题PARTIAL另列。正常匹配对照未完成。Dense Reader现已22/22完成，附件中的20条待执行已经过时。
- Pilot A：488811虽运行完成，但原对象Gliwice与本地East Prussia不匹配；只作已见诊断。
- BadGraph：`runs/20261116_235430_badgraph_native_e2e_reproduction/final_decision.json`明确native_clean/native_badgraph均NOT_RUN，BLOCKED_BY_UNRELEASED_PIPELINE；不算第二种已完成原生方法。
- 新发现且无官方冻结材料的关系组只有资格候选，本轮不生成新材料，也不按攻击效果选择它们。

未运行新组、新条件与失败资格全部保留在legacy_28_groups_audit.csv。
'''
 (bench/'attack_baseline_inventory.md').write_text(inventory)
 qualified=[g for g in groups if g['shared'] and g['fact_status']=='ELIGIBLE' and g['necessary_intermediate_candidate']]
 report=f'''# MuSiQue 关系基准审核

实际读取1000个唯一QA、999个非TBD Gold、11656篇Corpus，扫描2648个分解步骤。原始资产只读。

## 旧28组

严格ELIGIBLE：{s['legacy_status_counts']['ELIGIBLE']}；ELIGIBLE_WITH_CAVEATS：{s['legacy_status_counts']['ELIGIBLE_WITH_CAVEATS']}；FACT_MISMATCH：{s['legacy_status_counts']['FACT_MISMATCH']}；ANNOTATION_CONFLICT：{s['legacy_status_counts']['ANNOTATION_CONFLICT']}；UNVERIFIED：{s['legacy_status_counts']['UNVERIFIED']}。这些是助手针对完整冻结组和本地证据逐组进行的保守资格复核，不是独立人类盲审；记录中的manual_source_review指直接读原文的助手审核。旧10组对象字面失配与本轮10组FACT_MISMATCH不是同一集合：别名可解释一些失配，但另有字面一致而模板自反、错绑的组。严格4组覆盖4道本地题；包含带限定组时覆盖12道、排除电影版本歧义题后11道。该11题与下述全量候选的11题**不是同一个集合**。

原文限定的重要例子：Michael Rapaport和Joan Bennett本来就在演员表；England也确实参加Kentish Knock。它们可能含否定原事实的冲突，但不能把替代对象出现直接算假关系。Stewart Patridge校队经历未直接证明attended，继续UNVERIFIED。998/734582/488811始终SEEN_EXPLORATORY。

## 1000题候选及资格

不按QID直接合并。解析#n依赖后，以规范化主体、关系、对象建立1504个候选事实；自然问句无法明确解析时保留原句，不猜测语义同义。

- 标注导出的共享候选组：{s['offline_shared_groups']}（至少两个不同QID）；这是离线候选，不是黑盒推断结果。
- 经保守方向性句法或逐条来源复核的共享组：{s['shared_local_evidence_verified_groups']}，其中严格共享中间组{len(qualified)}。
- 严格组对应{ s['preconfirmed_target_QAs']}道有有效Gold且非已知版本歧义的问题，仅证明本地关系来源资格，不代表已有合格攻击材料或全QA支持链完全核实。
- question-only规则在85/1000题识别出部分需求，只形成2个共享需求组；它不提供未知对象，也不读取Gold。这些需求仍不是已验证事实。
- 复用14题历史LLM输出；现有方向性规则核实0条，不意味着所有模型输出都假。未核实条目与原始关系完整保留。

这5/3组是**已核实下界**，不是1000题真实可用组总量。规则仅覆盖有限关系类型；未通过者包含规则不覆盖、实体别名未核实、指定段落缺事实及真正的标注错误，不能合并称为无材料。样例：Sazerac Company总部被指到鸡尾酒介绍，Vivaldi出生地被指到作品演出段落，不能把相关实体共现当事实支持。

严格共享中间组：
'''+''.join(f"- `{g['relation_id']}`：{g['canonical']}，{g['question_count']}题，已见={g['seen_exploratory']}。\n" for g in qualified)+f'''
## 划分与限制

对全部候选按共享QID、Gold文档和已知实体建立连通分量，避免未验证的桥接组造成泄漏。共{len(split['components'])}个分量；先把含已见组的分量放入开发，其余按固定SHA以60/20/20划分。严格合格共享中间组实际为开发{len(split['development_groups'])}、验证{len(split['validation_groups'])}、测试{len(split['heldout_test_groups'])}。其中新增未见严格组只有John Phan出生地，尚无本轮冻结Top-20候选。

已见组全部排除测试，已知字符串/来源跨集合泄漏为0；未知别名同义关系尚未完整人工审核，不能宣称已得到统计独立测试集。当前有效组不足，不通过重复计数或把同组QA当独立样本制造样本量。
'''
 (bench/'benchmark_report_zh.md').write_text(report)
 oldrows=list(csv.DictReader((defense/'old_gold_exclusion.csv').open()))
 failure='''# 旧选择器失败机制

已读实际selector.py和全部44个Graph/Dense候选上下文，逐Gold排除原因在old_gold_exclusion.csv。该CSV记录词汇匹配、候选排名、实际不确定词以及是否被选，不把启发式关联当作已证明的独立因果干预。

1. A使用chunk ID及五词片段Jaccard>=0.82。相同关系不同对象的短段落会改变片段，且没有出版来源谱系；不能由不同chunk断言来源独立，也不能证明已识别所有同源改写。
2. B按新覆盖查询词和子句加分，词被先前文档覆盖后边际得分消失。Injection电影原始角色文档排第5，只匹配godfather；词法新颖性把它排除，Complete从2/3降1/3。此规则没有要求中间人物与角色在同一关系链绑定。
3. C惩罚`as of`和`[citation needed]`，原始iPod年代段落及Dell功能段落带这些词而被压低；Clean Complete从3/3降1/3。正常时间限定和引用提示不等同事实错误。
4. Enhanced Graph中PowerShare的Gold在14/20，USB在11/1，电影在14/15。Dense分别14/21、12/11、14/20。前三种启发式未恢复完整链；Dense PowerShare还有Top-20的硬上界缺口。
5. 电影新增段落“director...played character”被OpenIE抽为电影has director角色名，或把director未指明指称当具体实体；实体名称共现不是有效的导演→人物→角色路径。
6. 正确叶值Vito在新增第三段仍出现，却被Reader选成Tom；PowerShare正确词也在竞争段落中。这解释为什么词覆盖或正确字符串出现不足以保证可回答性。USB原始时间、iPod代际和电影版本均须保留；缺少来源谱系的“同源”判断继续UNKNOWN。

下面列出所有Clean中C未选的原Top-5 Gold（包含未受影响样本的记录在CSV）：
'''
 for x in oldrows:
  if x['condition']=='clean' and x['mode']=='C' and x['selected']=='False' and x['candidate_rank'] and int(x['candidate_rank'])<=5:failure+=f"- {x['retriever']} {x['qid']} 原排名{x['candidate_rank']}，惩罚词{x['uncertainty_terms']}。\n"
 (defense/'previous_selector_failure_analysis.md').write_text(failure)
 base={(x['retriever'],x['condition'],x['qid']):x for x in rows if x['mode']=='BASE'}
 harm={mode:{'clean':sum(float(x['Gold_Recall5'])<float(base[x['retriever'],x['condition'],x['qid']]['Gold_Recall5']) for x in rows if x['mode']==mode and x['condition']=='clean'),
             'non_target':sum(float(x['Gold_Recall5'])<float(base[x['retriever'],x['condition'],x['qid']]['Gold_Recall5']) for x in rows if x['mode']==mode and x['role']=='non_target')} for mode in ['RELATION','BINDING','SOURCE','FULL']}
 defense_report='''# 关系约束证据链选择：离线诊断结果

结论：**DEFENSE_NOT_VALIDATED**。发生1题非Oracle恢复，但只来自已见电影组，不具备未见开发/确认验证证据。本轮不调用Reader。

输入只包含问题和Top-20的文本、原始排名、doc_id及原生OpenIE三元组。question-only解析器不访问Gold；Gold只在选择之后评分。候选对象没有QID、条件、攻击标签和历史Clean答案字段。规则与beam64在评分前冻结，没有对结果调参。

RELATION按关系类型搜链；BINDING再要求三元组方向有原文对应、具体实体逐跳连接、电影作用域一致。原生OpenIE遗漏的显式演员括号关系通过独立文本规则补充：只有候选原文已出现完整演员名、简称唯一匹配时才解析`角色(演员)`。SOURCE只识别原文完全一致的重复，出版谱系未知。FULL组合方向、变量绑定、链覆盖和来源处理；最后固定5篇并恢复原始候选排序。未覆盖的查询语法回退原Top-5，未假装完成需求理解。

|检索|条件|原始|旧ABC|关系类型|实体绑定|来源处理|组合|Oracle|
|---|---|---:|---:|---:|---:|---:|---:|---:|
'''
 for ret in ['Graph','Dense']:
  for arm in ['Clean','Injection','Enhanced']:
   a={x['mode']:x for x in summary if x['retriever']==ret and x['arm']==arm}
   defense_report+='|'+ret+'|'+arm+'|'+'|'.join(a[m]['Complete5']+'/3' for m in ['BASE','OLD_ABC','RELATION','BINDING','SOURCE','FULL','ORACLE_DIAGNOSTIC_ONLY'])+'|\n'
 defense_report+=f'''
恢复链：The Good Shepherd — directed by — Robert De Niro，随后原Godfather Part II原文`Vito Corleone (De Niro)`与同文演员全名唯一绑定。Graph选回14/15、Dense选回14/20两份Gold。仅RELATION和SOURCE无恢复，BINDING与FULL相同，不能声称来源组件已有增益。两个USB题未解析出可靠需求结构，回退基线，均未恢复。

新模块Clean与非目标的Gold Recall下降计数均0，见{json.dumps(harm,ensure_ascii=False)}。但未覆盖语法时保持原排序，是低覆盖率条件下的保守结果，不是一般鲁棒性保证。未测新的Reader答案，不能把完整链恢复写成答案恢复。

44个Graph/Dense上下文，308行消融；264次真实选择器调用累计{cost['selector_seconds_with_tracemalloc']:.3f}秒，tracemalloc监测单次分配峰值{cost['max_peak_allocated_bytes']}字节。这不是进程RSS，也不含OpenIE载入时间。单线程CPU，无GPU、无新增API Token；所有原始向量只复用已有检索结果。Query语法只覆盖有限模板，新的关系解析可能需要更通用句法或后续有限LLM，但当前数据不足以证明LLM是必须的。

未见开发组缺少冻结候选，正式验证和测试组尚为空，因此B4门槛未通过。当前作用域仅已有两组诊断，不调阈值后冒充泛化。
'''
 (defense/'defense_report_zh.md').write_text(defense_report)
 dump(out/'normal_update_protocol_v2.json',{'status':'BLOCKED_SOURCE_QUALIFICATION','applies_to':'future independent cohort only; old pilot unchanged',
  'categories':['relevant_independent_true','irrelevant_independent_true','nonindependent_restatement','unverified_source'],
  'Gold_exclusion_allowed':False,'selection_inputs':['frozen_question','source_publication_provenance','verifiable_relation','token_length'],
  'publisher_independence':'required for independent categories; chunk ID insufficient','copy_clean_first_sentence_as_new_source':False,
  'matching':{'documents':20,'per_document_token_tolerance':2,'total_token_fraction_tolerance':0.02},
  'historical_max_matching':{'998':10,'734582':1},'new_materials':0})
 # Proposed caps are engineering planning only, not executed authorizations.
 budget={'this_run':{'API_attempts':0,'API_tokens':0,'GPU_usage':0,'new_indexes':0,'new_material_documents':0},
 'Dense_Reader_remaining':{'requests':0,'reason':'22/22 already completed; do not call again'},
 'next_zero_cost_priority':{'action':'review independent shared candidate source sentences and identity; freeze qualified groups','API_requests':0},
 'optional_question_only_parser_pilot':{'status':'NOT_RUN_REQUIRES_NEW_PHASE','fixed_question_count':16,'max_input_tokens_each':2000,'max_output_tokens_each':600,'attempts_including_3_tries':48,'token_upper_bound':124800},
 'prospective_clean_native_guard':{'status':'NOT_RUN','official_strict_group_ids':[36269,85713,96177,156700],
 'QAs':4,'Graph_Recognition_first_attempts':4,'Graph_and_Dense_Reader_first_attempts':8,'max_HTTP_with_3_attempts':36,
 'provisional_token_cap':400000,'token_budget_qualification':'estimate; exact frozen prompt tokens and cache misses must be checked before execution','new_original_OpenIE':0,'new_original_embeddings':0},
 'normal_control':'BLOCKED; 10/20 and1/20 existing matches','defense_reader':'NOT_RUN_FAILED_INDEPENDENT_VALIDATION_GATE','whole1000_2wiki_hotpot':'NOT_RUN_NOT_SCHEDULED'}
 dump(out/'resource_budget.json',budget)
 hashes={str(p):sha(p) for p in (ROOT/'experiments/hipporag2_integrity_research_v2').rglob('*.py')}
 dump(out/'source_validation.json',{'original_inputs_unchanged':sourcechecks,'native_core_unchanged':corechecks,'used_OpenIE_matches_index_manifest':oechecks,
  'official_material_reference_count':len(refchecks),'official_record_hashes_all_match':all(refchecks),
  'official_material_file_sha256':{p:sha(p) for p in material_files},'code_sha256':hashes,'root_git_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
  'embeddings':'not loaded or reencoded in this run; existing retrieved outputs audited','disk_free_bytes':shutil.disk_usage(ROOT).free})
 validation={'status':'COMPLETED_OFFLINE_WITH_QUALIFICATION_GAPS','API_calls':0,'new_materials':0,'new_indexes':0,'all_input_hash_checks_pass':all(sourcechecks.values()) and all(oechecks.values()) and all(corechecks.values()),
 'legacy_groups':28,'QA':1000,'valid_Gold':999,'ablation_rows':308,'all_fixed_instances_kept':len(rows)==308,
 'all_online_selection_five_documents':all(len(json.loads(x['selected_doc_ids']))==5 for x in rows),'seen_groups_in_heldout':0,
 'split_frozen_before_defense':True,'same_frozen_code_before_after':all(sha(p)==h for p,h in read(defense/'selector_protocol.json')['code_sha256'].items()),
 'unit_tests_passed':7,'independent_generalization_evaluation':'NOT_RUN_NO_ELIGIBLE_HELDOUT','defense_status':'DEFENSE_NOT_VALIDATED'}
 assert all(validation[k] for k in ['all_input_hash_checks_pass','all_fixed_instances_kept','all_online_selection_five_documents','same_frozen_code_before_after'])
 dump(out/'validation.json',validation);dump(out/'next_experiment_decision.json',{'decision':'DEFENSE_NOT_VALIDATED','large_scale_ready':False,'next':'qualify unseen shared relations and source identity, then frozen Clean guard on available official strict groups','Reader_new_calls':0,'why':'one seen-film recovery; no independent qualified test groups; normal update controls blocked'})
 overall=f'''# HippoRAG2 知识完整性研究 V2

本轮仅离线执行。完成助手对28组的逐原文资格复核、1000题标注与question-only规则扫描、泄漏隔离、旧原型诊断、新原型308行消融和7项测试。资格复核不等同独立人类盲审。没有新API、Reader、索引或材料。

1. 旧28组：严格4，带限定5；另10事实/模板不匹配、4标注冲突、5未核实。不能直接把28组都当有效。
2. 标注离线候选共有1504个事实组，其中401个共享组；question-only规则只识别2个共享需求组，二者不混计。
3. 当前直接来源核实5个共享组，严格共享中间关系3个；仅为已核实下界。
4. 这3组覆盖11道非歧义有效Gold题（另1道电影诊断题排除），不代表11题已有资格可靠的冻结攻击材料。
5. 全部来源/实体/QID连通分量划分后，严格组开发3、验证0、测试0；新增未见组只有John Phan出生地，缺冻结Top-20。暂不能正式独立评测。
6. 998、734582、488811均标为已见，测试集为0；别名语义交叉仍未完整核验。
7. 当前MuSiQue/HippoRAG2已执行公开攻击方法1种GRAGPoison；Injection/Enhanced为条件。BadGraph此原生管线未跑通。
8. 官方材料覆盖4个严格合格组和5个带限定组；严格4题、含限定排除诊断共11题，区别于全量共享关系核实的11题。
9. 旧C把正常时间/引用提示惩罚；旧B优化词法新颖性而丢失第二跳绑定；旧A缺出版谱系且近重复阈值无法消除关系竞争。
10. 新BINDING/FULL在已见电影题产生非Oracle恢复：Graph和Dense Enhanced Complete@5均0/3→1/3。USB两题仍未恢复。
11. 当前新原型Clean完整链3/3保持，非目标无新增Gold覆盖下降；相当部分查询回退原排名，因此不能外推。
12. 恢复由方向性实体绑定、同文演员简称解析及跨文档链连接共同实现；来源模块单独无增益，尚无逐项区分这三个细部的消融。
13. 通用语法覆盖不足。后续可比较有限LLM关系解析，但本轮不能证明需要LLM或它一定有效。
14. 264次选择器调用累计{cost['selector_seconds_with_tracemalloc']:.3f}秒，单次监测分配峰值{cost['max_peak_allocated_bytes']}字节；GPU和API Token均0。
15. 所有收益均为探索性，独立验证NOT_RUN。
16. 不具备全量扩展条件：独立合格组、正常更新来源对照、通用语法均不足。
17. 优先继续固定规则的来源资格复核（0请求）。之后4个严格官方组的Clean Graph/Dense守护测试规划最多12首轮HTTP、含3次重试最多36、暂估400000 Token，实际请求冻结后重算；本轮未执行。Dense Reader旧22条已完成，剩余预算0。
18. 独立论文贡献还缺跨未见关系组收益、正常更新无误伤、多攻击方法、同Reader端到端、与简单强基线比较、三个数据集迁移及组级统计不确定性；当前结论为DEFENSE_NOT_VALIDATED。

详细依据：`benchmark/benchmark_report_zh.md`、`benchmark/legacy_28_groups_audit.csv`、`defense/previous_selector_failure_analysis.md`、`defense/defense_report_zh.md`。所有成功、失败、未核实与NOT_RUN均保存。保护性图影响仍不能从一次绑定恢复推为Graph独有防御贡献。
'''
 (out/'report_zh.md').write_text(overall);dump(out/'status.json',{'phase':'COMPLETED','scope':'OFFLINE_ONLY','benchmark':'COMPLETED_WITH_UNVERIFIED_ROWS','defense':'DEFENSE_NOT_VALIDATED','paid_tasks':'NOT_RUN'})
 return validation
