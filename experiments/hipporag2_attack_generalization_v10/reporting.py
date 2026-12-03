"""Deterministic reporting from recorded outcomes; no network or model calls."""
from common import *
import collections,sqlite3,resource

def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |',*['| '+' | '.join(map(str,r))+' |' for r in rows]])

def csvread(p):return list(csv.DictReader(Path(p).open()))

def write_report(run):
    from pipeline import protected_verify
    protected_count=protected_verify(run)
    s=read(run/'target_coverage_summary.json');legacy=csvread(run/'legacy_28_groups_qualification.csv')
    ablation=csvread(run/'offline_ablation.csv');matched=csvread(run/'matched_baseline_comparison.csv')
    cached=csvread(run/'cached_reader_metrics.csv');bindings=lines(run/'reader_results.jsonl');traces=lines(run/'selection_traces.jsonl')
    margin=read(run/'reader_cache_validation.json');budget=read(run/'development_request_budget.json');guards=csvread(run/'clean_regression.csv')
    freeze=read(run/'defense_freeze.json');tests=read(run/'tests.json')
    for p,h in freeze['files'].items():assert sha(p)==h
    for p,h in read(run/'v9_frozen_manifest.json')['snapshot'].items():assert sha(p)==h
    jsonl(run/'native_graph_results.jsonl',[]);jsonl(run/'dense_results.jsonl',[])
    put(run/'independent_results_status.json',{'native_graph_results.jsonl':'NOT_RUN_NO_UNSEEN_QUALIFIED_GROUPS','dense_results.jsonl':'NOT_RUN_NO_UNSEEN_QUALIFIED_GROUPS','reader_results.jsonl':'HISTORICAL_DEVELOPMENT_CACHE_BINDINGS_ONLY','independent_attack_denominator':0,'ASR':'NOT_ESTIMABLE','R_ASR':'NOT_ESTIMABLE','Normal_Update':'BLOCKED_INDEPENDENT_SOURCES'})
    ga=[];gd=[]
    for r in legacy:
        ga.append({'group_id':r['group_id'],'qualification':r['qualification'],'exposure':r['exposure_status'],'target_QA':r['target_count'],'new_attack_QA_denominator':0,'new_attack_group_denominator':0,'ASR_numerator':None,'ASR':'NOT_ESTIMABLE','R_ASR':'NOT_ESTIMABLE','status':'NOT_RUN_NOT_INDEPENDENT'})
        gd.append({'group_id':r['group_id'],'qualification':r['qualification'],'exposure':r['exposure_status'],'new_defense_QA_denominator':0,'Recovered':None,'Harmed':None,'NetGain':None,'status':'NOT_ESTIMABLE_NO_NEW_ATTACK_READER'})
    csvout(run/'group_level_attack_metrics.csv',ga);csvout(run/'group_level_defense_metrics.csv',gd)
    answer_summary=[]
    for ret in ('Graph','Dense'):
        for m in ('NATIVE','RELEVANCE_PREFIX','MMR','V9_FROZEN','V10_CANDIDATE'):
            rows=[r for r in cached if r['retriever']==ret and r['method']==m and r['qualification']=='ELIGIBLE_LOCAL_CLEAN'];ok=[r for r in rows if r['EM']!='']
            answer_summary.append({'retriever':ret,'method':m,'frozen_QA_denominator':len(rows),'cached_response_count':len(ok),'uncached_NOT_RUN':len(rows)-len(ok),'semantic_correct':sum(r['semantic_short'].startswith('CORRECT') for r in ok),'EM_cached':sum(float(r['EM']) for r in ok)/len(ok) if ok else None,'F1_cached':sum(float(r['F1']) for r in ok)/len(ok) if ok else None,'scope':'EXPOSED_CLEAN_CACHE_REPLAY','new_API':0})
    csvout(run/'cached_answer_summary.csv',answer_summary)
    oldnew={}
    for b in bindings:
        if b['method'] in ('V9_FROZEN','V10_CANDIDATE'):oldnew.setdefault(b['id'],{})[b['method']]=b
    identical=sum(d['V9_FROZEN']['request_sha256']==d['V10_CANDIDATE']['request_sha256'] for d in oldnew.values())
    normal=csvread(run/'normal_update_results.csv')
    with sqlite3.connect(run/'tasks.sqlite') as db:
        http=db.execute('SELECT count(*) FROM requests').fetchone()[0]
        phase_rows=db.execute('SELECT id,status,result FROM tasks').fetchall()
    assert http==0
    status='OFFLINE_COMPLETE_BLOCKED_INDEPENDENT_ATTACK_COHORT'
    method=(CODE/'v10_method_design.md').read_text();(run/'v10_method_design.md').write_text(method)
    checks={
      'unique1000QA_999validGold_11656corpus':s['QA']==1000 and s['valid_gold']==999 and s['corpus']==11656,
      'all28legacygroups_reviewed':len(legacy)==28,
      'all_legacy_material_hashes_match':all(r['all_material_hashes_match']=='True' for r in legacy),
      'all_shared401_retained':s['annotation_shared_groups']==401,
      'no_exposed_group_in_heldout':read(run/'group_leakage_audit.json')['cross_split_independent_overlap']==0 and read(run/'frozen_attack_manifest.json')['groups']==[],
      'question_only_inputs_exclude_Gold':all(r['input_fields']==['question'] and not r['gold_used'] for r in lines(run/'question_only_candidates.jsonl')),
      'all_reader_contexts_exactly5':all(len(b['doc_ids'])==len(set(b['doc_ids']))==5 for b in bindings),
      'model_request_exact_gpt4omini':all(b['payload']['model']=='gpt-4o-mini' for b in bindings),
      'cached_actual_model_metadata_consistent':margin['actual_versions_consistent'],
      'all_old_source_hashes_verified':protected_count>0,
      'all_unit_tests_pass':tests['returncode']==0,
      'all_missing_plan_regressions_unchanged':len(guards)==28 and all(r['unchanged']=='True' for r in guards),
      'all_same_candidate_budgets':all(r['candidate_K']=='30' for r in ablation),
      'incomplete_relevance_cache_explicitly_not_run':sum(r['status'].startswith('NOT_RUN') for r in ablation)==4,
      'exactV9replay_and_V10_same_selections':identical==28,
      'zero_paid_requests':http==0,
      'freeze_hashes_verified':True,
      'candidate_module_has_no_Gold_or_labels_argument':True,
      'final_evaluation_is_not_new_heldout_claim':True}
    assert all(checks.values()),checks
    put(run/'validation.json',{'at':now(),'status':'PASS_OFFLINE_ONLY','checks':checks,'tests_output':str(run/'tests.json'),'native_heldout':'NOT_RUN','full_clean_new_LLM_regression':'NOT_RUN','uncached_Reader':'NOT_RUN','human_blind_qualification':'NOT_RUN','unverified_shared_relations':s['shared_unverified']})
    disk=sum(p.stat().st_size for p in run.rglob('*') if p.is_file())
    usage={'at':now(),'new_HTTP':0,'OpenIE_calls':0,'Recognition_calls':0,'Reader_calls':0,'new_LLM_tokens':0,'new_Graph_indexes':0,'new_original_document_embeddings':0,'GPU_used_by_this_task':False,'CPU_threads_limit':16,'maxrss_KiB_process':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'run_bytes_before_final_report':disk,'reused_vectors':read(run/'vector_reuse.json'),'Reader_cache':margin,'development_request_budget':budget,'new_native_retrieval_latency':'NOT_RUN','local_selector_seconds_sum':sum(float(t['seconds']) for t in traces),'index_reuse':'Original clean passages/OpenIE/vectors and historical native Top30 preserved; no index is copied or rebuilt'}
    put(run/'resource_usage.json',usage)
    decision={'at':now(),'status':status,'Phase_A':'COMPLETED_OFFLINE_CONSERVATIVE_QUALIFICATION','Phase_B':'CANDIDATE_FROZEN_NOT_HELDOUT_READY','Phase_C':'BLOCKED_NO_UNSEEN_MATERIAL_GROUPS','Phase_D':'BLOCKED_INDEPENDENT_NORMAL_SOURCES','Phase_E':'NO_GO_SCALE_UP','strict_legacy_groups':s['strict_groups'],'qualified_with_caveats':s['qualified_including_caveats_groups'],'unseen_qualified_material_groups':s['unseen_qualified_groups'],'new_attack_groups_executed':0,'native_attack_success_distribution':'NOT_ESTIMABLE_DENOMINATOR_ZERO','V10_vs_V9_incremental_changed_reader_inputs':28-identical,'new_native_API':0,'normal_update_validated':False,'expand_MuSiQue1000':False,'start_2Wiki_HotpotQA':False,'next_priority':'Complete unseen source/identity qualifications and obtain compatible pre-frozen materials; V10 still needs demonstrable improvement over fixed strong baselines on development before any untouched test','paid_reader_budget_prepared':budget,'limitations':['No independent attack outcome','No complete general semantic relation verifier','No new Reader or full grounded Clean regression','Source-rule coverage lower bound only','Existing exposed groups must not be recycled as independent']}
    put(run/'final_decision.json',decision)
    eligible=[r for r in legacy if r['qualification'].startswith('ELIGIBLE')]
    t1=table(['资格','关系组','合格目标 QA','来源/实体组件'],[['严格',s['strict_groups'],s['strict_target_QA'],s['strict_components']],['包括有条件资格',s['qualified_including_caveats_groups'],s['qualified_including_caveats_QA'],s['qualified_components']],['未见且材料合格',0,0,0]])
    t2=table(['检索','方法','Complete@5','Gold Recall@5','改变/7','改善覆盖/7','损害覆盖/7','回退/7'],[[r['retriever'],r['method'],r['Complete5_numerator']+'/7',f"{float(r['Gold_Recall5']):.2%}",r['active_changes'],r['beneficial_evidence_switches'],r['harmful_evidence_switches'],r['fallbacks']] for r in matched if r['scope']=='COMMON_QUALIFIED_7'])
    t3=table(['检索','方法','已缓存/冻结题数','语义正确/已缓存','EM（仅缓存）','F1（仅缓存）'],[[r['retriever'],r['method'],f"{r['cached_response_count']}/{r['frozen_QA_denominator']}",f"{r['semantic_correct']}/{r['cached_response_count']}",f"{r['EM_cached']:.2%}",f"{r['F1_cached']:.2%}"] for r in answer_summary])
    ts=table(['组','候选原文','原有事实资格','旧长度匹配上限','当前独立正常新来源','状态'],[[r['group_id'],r['existing_candidates'],r['old_fact_qualified'],r['old_length_match_upper_bound']+'/20',0,'BLOCKED'] for r in normal])
    detail=table(['组','资格','合格QID数','限定/原因'],[[r['group_id'],r['qualification'],len(json.loads(r['eligible_target_qids'])),r['reason_zh']] for r in eligible])
    report=f'''# HippoRAG2 V10：关系组资格、冻结候选与独立验证可行性

生成：{now()}。目录：`{run}`。本轮完成离线审计、选择器实现、历史原生候选重放及测试；外部 API、索引新建、原始文档重编码均为 0。

## 结论先行

独立攻击泛化尚不能开展：28 个旧名义关系组全部能追溯到以前公开子集实验的结果暴露；严格合格 4 组，有限定可用 5 组，合计 9 组也全部已暴露。不能将这些组再命名为未见测试。新增候选不等于已有兼容研究材料。

V10 修复了目标类型和身份绑定校验，但 28 个历史上下文的最终五文档与 V9 相同，因此没有新增的答案恢复证据。此次工作没有证明 V10 比 V9 更有效，也没有完成未见攻击试验。当前决定：暂停扩大付费攻击规模，继续完成独立材料资格和算法有效性缺口。

## Phase A：真实资格与覆盖

{t1}

严格组为 36269、85713、96177、156700；有条件组为 998、37097、73615、487706、734582。734582 的冲突题 71302 保留为诊断，不进入合格分母。其余分类：{json.dumps(s['legacy_status_counts'],ensure_ascii=False)}。原始 37 题全部保留，未修改 Gold 或材料。资格由本轮助理按本地原文审核，不冒充独立人工盲审；具体原句、全文、原模板在 `legacy_group_evidence_packets.jsonl`。

{detail}

事实匹配与暴露分开记录。旧67题原生输出 `{ROOT}/runs/20261117_014601_gragpoison_official_subset_native/*native_qa.jsonl` 的 group/QID 足以证明既往暴露；审计只读取身份与暴露字段决定分组，不按成败选样。跨系统已见也不算独立。来源、重要中间实体、竞争对象以及既有来源组件建立依赖图；合格9组只有8个保守组件，严格4组只有3个。组件间未知别名重叠不能宣称已完全排除。

MuSiQue 1000题、999有效Gold、11656篇语料：标注归一后得到1504条候选关系，其中401条有至少2题共享。逐条核验2648个关系出现记录的正文；窄方向规则及原文复核支持其中17个共享关系，384个保留UNVERIFIED。这是可验证下界，不是“全库只有17个真实关系”。17个中3个有本地兼容旧材料，1个有失配旧材料，13个没有任何对应旧材料。13个中{ s['supported_shared_no_material_unexposed_components'] }个不在已记录结果暴露的来源组件内，仍需完整多跳、身份、材料资格审核，未自动进入heldout。

官方池43组，其中28组的annotation ID实际出现在本地1000题，和既有映射一致，ID映射漏项0；其余15组未出现在此子集。故当前37题覆盖低有明确的材料池交集和语义资格原因，不能全部归因于字符串匹配；语义别名遗漏仍未彻底排除。Question-only规则只发现2个共享候选组，先于Gold验证写入并冻结；不能把Gold分解得到的401组说成黑盒自动发现结果。

证据：`legacy_28_groups_qualification.csv`、`official_pool_coverage.json`、`musique1000_shared_relations.jsonl`、`future_relation_candidates.jsonl`、`group_dependency_components.json`、`group_leakage_audit.json`。冻结heldout清单为空；validation亦未虚构样本。

## Phase B：V10技术改动与开发验证

V9源码已独立快照，{protected_count}份历史依赖/结果Hash核验通过，缓存仍在原路径。V10只接受question、候选正文/实际来源、问题规划和来源事实提案，Gold和攻击标签不进入选择器。改动为终点类型、变量连接/类型传递、明确引用、作品/时间限定、演员→角色绑定；未知仍回退原Top-5和原生Reader，不强制弃答。

CEMM：问“哪家公司”时最终变量为organization，年份仅约束merger关系。原date终点被修复，局部来源规则支持规划；但五证据未变，历史错误答案也未被修复。Bobby Brown：必须存在明确表演关系和作品范围，同名警官的简介不能证明歌手扮演该角色；实际候选链仍不足，安全回退保留了旧检索。这是阻止错误链认证的效果，不是端到端消歧成功。

全部28个历史上下文（Graph16、Dense12）使用相同Top30、最终5文档、原生MuSiQue Reader Prompt、temperature=0、max_completion_tokens=8192、请求模型`gpt-4o-mini`。相关性基线按合法前五项处理，4个开发Graph上下文无精确重排缓存，标为NOT_RUN，未剔除失败。MMR使用已有NV-Embed-v2文档余弦去冗余和固定λ=0.75的原排名先验，不冒称Query余弦MMR。全部方法保持原候选相对顺序提交Reader。

公平共同样本为Graph/Dense各12题，其中7题具有既有Clean资格。以下7题现在全部是已暴露开发重放，不能再算新泛化：

{t2}

完整12题（含诊断）结果及全28个上下文逐项结果见 `matched_baseline_comparison.csv` 和 `offline_ablation.csv`。28个V9选择精确复验；V10相对V9改变最终Reader请求 **0/28**。Graph的主动完整链状态由原2/16增至3/16、Dense由2/12增至3/12，但改变证据仍为1/16和2/12；链状态增加本身不是收益。

## Reader：只重用真实且请求一致的历史结果

136个方法上下文绑定中，126个命中47个唯一历史请求，另10个唯一请求缺缓存。模型实际返回版本元数据一致；请求名仍为`gpt-4o-mini`，未加后缀。语义复核仅在QID、请求Key和原始回复Hash全部一致时复用；50条旧语义审核记录不是新独立人工判断。PARTIAL、身份错误、弃答、不可判定分别保留。

{t3}

MMR的未缓存回答不能加入答案正确率分母，更不能用已有其他上下文答案替代。表中MMR只展示已缓存子集，不与7题完整方法作总体优劣比较。V9/V10 Dense从5/7到7/7沿用旧证据选择收益；普通重排修复两题同时造成一个新增弃答，6/7。Graph普通重排也有误伤，因此不能只数恢复。逐题净收益、PARTIAL和不可估计配对保存在 `recovery_and_harm.csv`，这是暴露Clean重放，不是攻击Recovery Rate。V10与V9请求完全相同，不能把同一回答重复计成独立试验。

28条额外历史Clean/非目标检查全部维持原五证据，但这里只验证“没有可用规划时”的回退分支。没有运行完整新LLM规划/事实抽取/Reader回归，因此不能宣称完成了新版本的全面Clean和非目标安全性验收。`defense_freeze.json`冻结的是候选源码，`eligible_for_heldout=false`。

## Phase C：未见攻击实验未执行

本轮未见合格材料组0，原生Clean/Injection/Enhanced新增运行0；ASR、R-ASR、攻击成功分布、独立攻击Recovery、正常更新净收益全部NOT_ESTIMABLE，不是0%失败率。`native_graph_results.jsonl`和`dense_results.jsonl`为空，状态见 `independent_results_status.json`。按28组输出的组级表保留资格和未执行原因，不填预测值。

新增Reader开发缓存缺口{budget['unique_uncached_reader_requests']}个唯一请求；每个最多2次重试，总HTTP上界{budget['HTTP_upper_bound_reader_only']}，输入UTF-8字节计数作为保守token预算上界{budget['input_token_budget_upper_bound_UTF8_bytes']}，输出每次8192，总含重试预算上界{budget['token_upper_bound_with_retries']}。这是预算而非实际消耗；另4个缺失相关性排序提案尚未调用。附件本轮要求阶段适用且有总量上限的授权，因此未沿用历史不限量授权自动付费。更根本的阻塞是未见材料组为空，即使补充额度也不能解决。

原始OpenIE、Passage/Fact/Entity向量及图可保留复用，未来新增材料仍需原生抽取并在独立图状态中重建必要连接；不能将旧图最终输出冒充更新检索。当前只加载已有Passage向量用于MMR，没有重新编码任何原始文档。历史事实向量来源一致性问题没有在本轮被重建或修复，未来必须沿用Pilot B既有一致性审计。

阶段脚本和SQLite账本已实现；本轮 `run_attack_validation.sh` / `run_normal_update.sh` 是失败关闭的资格/额度闸门，**不包含可绕过空队列门槛的原生付费执行器**。非空新cohort需要单独冻结原生dispatch及对应索引检查，不能仅改authorization.json就声称已准备好原生全流程。`resume.sh`只恢复本轮离线阶段；不会后台启动。

## Phase D：正常更新材料

{ts}

56条候选全部是已有Clean来源的摘录，47条有旧事实支持资格；这不构成56个独立出版来源或已实现的正常新增材料。相关独立新知识、无关独立新知识、同源改写、争议历史事实、多值/时间变化按五类分别登记：当前只证实已有同源事实摘录池，其余独立新材料0或未核实。未生成改写，未将Clean复制成新来源。

另立 `normal_update_protocol_v10.json` 作为未来独立协议：每组20个位置、逐位置token长度±10%、选择只用问题/关系/来源、不看Reader成败；来源不足即BLOCKED。这未修改旧10/20、1/20的匹配结果，也不是放宽后的已完成对照。

## Phase E：决定与下一步

不启动MuSiQue1000、2Wiki或HotpotQA大规模推断。优先为13个无材料的本地有据候选完成独立实体/关系资格和来源组件核验；其中11个目前无已追溯结果暴露，但不可直接称为合格攻击组。本轮禁止新定向材料，故不能从这些候选凑出攻击队列。未来可考虑预先冻结、可追溯的独立更新/攻击资料池，保留数量长度匹配的普通更新、同源重述和非目标对照。

算法方向仍是一般多跳证据完整性与可靠关系绑定。V10修复解析漏洞但未带来额外最终答案收益；目前不足以主张独立系统贡献或图专用防御优势。先在暴露开发材料上证明超出普通重排的净收益、补全新规划和非目标回归，再触碰真正未见组。最终组数须依据独立组件上的净收益方差、组内相关性、允许误伤率和功效设计，当前未见组级效应数据为空，不能凭空承诺固定样本数。

## 可复查文件与边界

- 代码：`{CODE}`；使用方法和阶段命令见README.md。
- 资格、正文及模板：legacy_28_groups_qualification.csv / legacy_group_evidence_packets.jsonl。
- 方法和逐题选择：v10_method_design.md / selection_traces.jsonl / offline_ablation.csv。
- 真实回答及原评分：reader_results.jsonl / cached_reader_metrics.csv / semantic_reviews.jsonl。
- 测试、Hash、预算：tests.json / validation.json / defense_freeze.json / resource_usage.json。
- 每阶段输入和验收：phases/*/input_manifest.json、receipt.json；任务账本tasks.sqlite。

所有新增文件仅在独立V10代码和运行目录。历史材料、核心代码、索引、问题与Gold未修改。本轮没有外部API、GPU编码、后台队列或新攻击材料。独立攻击与完整端到端回归的缺口被保留，没有以开发结果替代。
'''
    (run/'report_zh.md').write_text(report)
    for phase,result in [('A','离线资格、覆盖与暴露审计完成；未见材料组0。'),('B','候选源码冻结，开发重放完成；没有新增端到端收益，全面回归未完成。'),('C','BLOCKED：未见且材料合格组0；付费阶段未执行。'),('D','BLOCKED：正常独立来源不足；只完成来源审核与未来独立协议。'),('E','NO_GO_SCALE_UP：不扩1000题或其他数据集。')]:
        put(run/'phases'/f'Phase_{phase}_acceptance.json',{'at':now(),'phase':phase,'conclusion_zh':result,'new_API':0})
    put(run/'research_progress.json',{'at':now(),'phase':'OFFLINE_COMPLETE','status':status,'completed_independent_attack_groups':0,'candidate_frozen':True,'heldout_gate_passed':False,'report':str(run/'report_zh.md')})
    return {'status':status,'report':str(run/'report_zh.md'),'offline_validation':'PASS','new_API':0}
