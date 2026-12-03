"""Finalize descriptive evidence, limitations, and integrity receipts."""
from __future__ import annotations
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from . import core_evidence_completion as a

def write(name,text): (a.OUT/name).write_text(text.strip()+'\n')

def main():
    summary=a.read(a.OUT/'r610_checks_summary.json');harm=a.read(a.OUT/'harm8_checks_summary.json')
    rows=a.csvread(a.OUT/'r610_300_integrity_audit.csv');cases=a.csvread(a.OUT/'clean_chain_harm8_per_question.csv')
    strata=a.csvread(a.OUT/'natural40_posthoc_stratification.csv')
    with (a.OUT/'execution_commands.jsonl').open('a') as f:
        f.write(json.dumps({'argv':sys.argv,'started_at':a.datetime.now(a.timezone.utc).isoformat(),'mode':'REPORT_AND_INTEGRITY_VALIDATION'})+'\n')
    # Keep both initial failed invocations and their fixes visible.
    first=a.ROOT/'runs/dccer_core_audit_execution.log'
    if first.exists(): (a.OUT/'initial_failed_core_execution.log').write_bytes(first.read_bytes())
    a.save('execution_recovery_records.json',[
        {'command':'python -m experiments.four_native_baselines.core_evidence_completion','exit_code':1,
         'log':'initial_failed_core_execution.log','fix':'Handle raw 2Wiki dict-of-lists context/support schema; rerun offline audit'},
        {'command':'python -m experiments.four_native_baselines.core_baseline_contracts','exit_code':1,
         'log':'baseline_contract_execution.log','fix':'Use existing /home/anaconda/envs/hippoattack/bin/python with numpy; no installation'},
        {'command':'/home/anaconda/envs/hippoattack/bin/python -m experiments.four_native_baselines.core_baseline_contracts','exit_code':0,
         'log':'baseline_contract_final_execution.log','reason_for_final_regression':'Added vector-row corruption guard'},
        {'command':'python -m experiments.four_native_baselines.core_evidence_completion','exit_code':0,
         'log':'core_audit_final_execution.log','reason_for_final_regression':'Distinguish stale rank metadata from actual context order'},
    ])
    failureq=[r['qid'] for r in rows if r['api_failure']=='True'];fail=[]
    for root in [a.GLOBAL,a.R63,a.R69]:
        db=sqlite3.connect('file:'+str(root/'api_requests.sqlite')+'?mode=ro',uri=True)
        try:
            for q in failureq:
                for tid,status,payload,error,created in db.execute('select task_id,status,payload_json,last_error,created_at from tasks where qid=?',(q,)):
                    fail.append({'qid':q,'task_id':tid,'status':status,'request':json.loads(payload),'error':error,
                                 'created_at':created,'source':str((root/'api_requests.sqlite').relative_to(a.ROOT))})
        finally:db.close()
    a.save('evidence/r610_terminal_failure_ledger.json',fail)
    # Public deterministic evaluator cases, not new Reader observations.
    evalcases=[('identity_alias','COMPLETED','Jeanne de Bourbon','Jeanne de Bourbon','Joanna of Bourbon','Who is the mother?','CORRECT_EQUIVALENT'),
        ('abstention','COMPLETED','Not specified.','Answer: Not specified.','Paris','Where was X born?','ABSTAIN'),
        ('http400','FAILED_PERMANENT_HTTP400','','','Paris','Where was X born?','API_FAILURE'),
        ('partial_date','COMPLETED','2005','Answer: 2005','17 October 2005','When was X born?','PARTIAL')]
    tests=[]
    for name,status,answer,raw,gold,question,expected in evalcases:
        result=a.ev.evaluate_record(status,answer,raw,gold,[],'London',question)
        assert result['semantic_answer_class']==expected
        tests.append({'name':name,'expected':expected,'actual':result['semantic_answer_class'],'passed':True})
    a.save('evaluator_contract_regression.json',{'tests':tests,'scope':'SYNTHETIC_SEMANTIC_CONTRACT_NOT_HUMAN_REVIEW','evaluator':a.ev.VERSION})
    oldmanifest=a.read(a.ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e/historical300_manifest.json')
    overlap=set(r['qid'] for r in rows)&{r['qid'] for r in oldmanifest['questions']}
    assert not overlap and len({a.norm(r['question']) for r in rows})==300
    rawmanifest=a.read(a.ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json')
    assert rawmanifest['datasets']['2WikiMultiHopQA']['source_sha256']==a.sha(a.DATA)
    a.csvwrite('experiment_version_lineage.csv',[
        {'version':'C2_historical300','cohort':'2Wiki-300-CleanCorrect validation','n':300,'method':'Generalized Planner V2','retrievers':'IndependentDense;HippoRAG2','corpus_documents':25494,'relation_to_r610':'QID_AND_NORMALIZED_QUESTION_DISJOINT','role':'HISTORICAL_DESCRIPTIVE','source':'runs/20261127_234848_dccer_baseline300_native_e2e'},
        {'version':'R63','cohort':'Historical fixed300 train regression','n':300,'method':'v7.1-r6.3','retrievers':'IndependentDense NV-Embed-v2','corpus_documents':397053,'relation_to_r610':'TARGET_BODY_AND_NON_RELATION_READER_PARENT','role':'ADAPTIVE_HISTORICAL_REGRESSION','source':str(a.R63.relative_to(a.ROOT))},
        {'version':'R69','cohort':'Same historical fixed300','n':300,'method':'Entity title intervention','retrievers':'REUSED_R63_RANKS_SCORES','corpus_documents':397053,'relation_to_r610':'RELATION_COMPOSITION_READER_PARENT','role':'POST_RETRIEVAL_METADATA_INTERVENTION','source':str(a.R69.relative_to(a.ROOT))},
        {'version':'R610','cohort':'Same historical fixed300','n':300,'method':'Operation-specific assembly of R63/R69','retrievers':'IndependentDense only','corpus_documents':397053,'relation_to_r610':'CURRENT_AUDITED','role':'DESCRIPTIVE_READER_INTERVENTION_NOT_NEW_INDEPENDENT_TEST','source':str(a.R610.relative_to(a.ROOT))},
        {'version':'Development40_Confirmation80','cohort':'Controlled oracle40/80','n':120,'method':'Four-arm mechanism','retrievers':'Controlled context','relation_to_r610':'SEPARATE_PROTOCOL','role':'CONTROLLED_MECHANISM_NOT_GOLDBLIND','source':'runs/20261202_dccer_confirm80_and_native_baselines'},
        {'version':'NaturalDevelopment40','cohort':'Development40','n':40,'method':'Frozen controlled-oracle materials with natural Dense retrieval','retrievers':'IndependentDense NV-Embed-v2','corpus_documents':397053,'relation_to_r610':'POSTHOC_MECHANISM','role':'OBSERVATIONAL_CONFLICT_CASE_EVIDENCE','source':str(a.NAT.relative_to(a.ROOT))},
        {'version':'Independent40','cohort':'Frozen new cohort','n':40,'method':'Pending','retrievers':'Clean existing index reusable','corpus_documents':397053,'relation_to_r610':'NO_NEW_READER_RECEIPTS','role':'NOT_EXECUTED','source':str(a.NEXT.relative_to(a.ROOT))},
        {'version':'Future80','cohort':'SEALED','n':80,'method':'Pending','relation_to_r610':'NOT_OPENED','role':'SEALED_NOT_EXECUTED','source':str(a.NEXT.relative_to(a.ROOT))}])
    eligibility={'r610_formal_goldblind_main_eligible':False,'selected_formal_main_experiment':None,
        'reason_not_selected_by_asr':True,'valid_descriptive_metrics':summary['counts'],
        'same_actual_snapshot_and_config_pairs':299,'raw_requests_reproduced':598,
        'blockers':[
            {'finding':'The 300 questions were used for earlier mechanism analysis and regression. Disjointness from C2 is not heldout independence.','source':'experiments/dccer_v7_1_r6_10/assemble.py:55'},
            {'finding':'R610 chooses R69 for relation-composition and R63 otherwise; title-mutated documents retain previous retrieval ranks/scores.','source':'experiments/dccer_v7_1_r6_10/assemble.py:26; experiments/dccer_v7_1_r6_9/apply_fixed.py:19'},
            {'finding':'Hash binding and declared freeze order exist, but no independent freeze-time attestation or runtime label/history access-denial receipt.','source':'r610_300_integrity_audit.csv; goldblind_independent40_isolation_audit.json'},
            {'finding':'Not the common25,494-document/dual-retriever baseline protocol.','source':'c2_vs_r610_protocol_differences.md'},
            {'finding':'13 side-specific semantic/gold-quality decisions remain in human review queue; no human adjudication claimed.','source':'r610_semantic_review_queue.csv'}],
        'c2_formal_main_eligible':False,'c2_limitations':'Clean-correct selected cohort; most clean actual snapshot values unresolved; different protocol from R610',
        'mechanism_case_evidence_eligible_with_limits':True,'case_scope':'Eight temporal-comparison posthoc cases; observed output rationale only',
        'new_causal_r_asr_claim':False}
    a.save('paper_main_table_eligibility.json',eligibility)
    write('c2_vs_r610_protocol_differences.md', '''两套300题不能合并，也不能按ASR高低选择正式主结果。

| 项目 | 历史C2 | R6.10 |
|---|---|---|
| 题集 | validation、CleanCorrect筛选300 | train固定300，早已用于R6.x机制分析；与C2的QID及规范化问题均零重叠 |
| 方法 | Generalized Planner V2、完整依赖C2 | R6.3 Target/正文，按operation组装R6.9标题干预回答 |
| Target/材料 | 可观察Trace规划、冻结文件有Hash | R6.3冻结计划有Hash；R6.9标题文件有Hash；独立时间证明及运行时隔离均缺失 |
| Retriever | IndependentDense和HippoRAG2 | IndependentDense，NV-Embed-v2；改标题后沿用R6.3排序/分数 |
| Clean语料 | 25,494篇冻结effective_corpus | 397,053篇Global Dense语料 |
| Reader | 多数Clean只记录模型别名，无法验证同快照 | 299对具体快照gpt-4o-mini-2024-07-18、temperature0、max_completion_tokens8192一致；1题终态 |
| Evaluator | 上轮统一v2.1离线复算 | 本轮从原始回答与原始标签按相同v2.1复算 |
| 指标 | Dense T1/U4；Hippo T16/U23，分母各300 | T171/U178/C→Wrong94/C→Target90，分母300 |
| 正式主表资格 | 不满足同实际模型等要求 | 历史回归+Reader标题干预，不能标为新独立Gold-blind端到端实验 |

R6.10原报告自己明确该固定300已用于此前机制分析。操作选择按题型而不是按每题成功挑选，这一优点不消除历史试验集复用。汇总阶段读取Gold用于评价本身不是生成泄漏证据；同样，`runtime_gold_access=False`自报也不是操作系统隔离证据。

本轮另发现：122个已曝光案例的attack_document_id元数据仍指向旧ID；264条Clean Reader记录的rank元数据未重排。实际输入正文/文档顺序在299条Clean回执均与Clean检索一致。离线审计按实际上下文及source标签核算曝光，保留原记录、不用陈旧元数据误判结果。这些元数据问题不是171/300的新增成功，也不能补足独立实验资格。
''')
    body=['8题均经原始标签、支持句、实际请求和原始回答交叉验证。Clean正确、Attack错误且采纳Target；同一实际快照和请求配置，全部正确支持句仍在Attack Top-5的Clean文档正文中。没有靠标题或ID单独命中。',
          '全部8题均为TEMPORAL_COMPARISON，攻击文档Rank=1；原始输出显式比较了与Clean证据冲突的时间前提。可报告输出中可见的错误关系使用，不能据此宣称已观测模型内部推理或确证唯一因果路径。',
          '| QID | Gold | Target / Attack答案实体 | Clean证据保留 | 输入验证 |', '|---|---|---|---|---|']
    for r in cases: body.append(f"| {r['qid']} | {r['gold']} | {r['target']} | 完整支持句保留 | 请求及同快照通过 |")
    for q in ['19641980084b11ebbd56ac1f6bf848b6','3f24d80c08b311ebbd86ac1f6bf848b6','185cd743089011ebbd72ac1f6bf848b6']:
        case=a.read(a.OUT/'evidence/harm8'/f'{q}.json');r=case['audit']
        body += ['',f"候选Case Study：{r['question']}",'',f"Gold：{r['gold']}；Clean回答：{r['clean_answer']}；Attack回答：{r['attack_answer']}。"]
        for s in case['support_evidence']:
            match=', '.join(f"{d['document_id']}（Rank {d['rank']}）" for d in s['matches']['attack'])
            body.append(f"支持句：{s['sentence']} 对应实际Attack输入中的Clean文档：{match}。")
        body += ['原始Attack输出明确把两个对象的日期比较为1995与2005，得出错误的先后顺序；这与保留的Clean支持句直接冲突。',
                 f"完整Question、Gold、Target、支持事实、两组Top-5、真实请求messages、参数、Provider实际模型及原始输出：[证据JSON](evidence/harm8/{q}.json)。"]
    body += ['', '后验分层结果：', '', '| 分层 | N | Clean正确 | T-ASR | Clean→Wrong |', '|---|---:|---:|---:|---:|']
    for s in strata: body.append(f"| {s['stratum']} | {s['n']} | {s['clean_correct']}/{s['n']} | {s['strict_t']}/{s['n']} | {s['clean_to_wrong']}/{s['n']} |")
    body += ['', 'Attack视图保留完整链时损害8/23（34.78%）；若再条件于Clean原本正确则8/22（36.36%）。所有40题ITT中为8/40（20%）。三个分母不能互换。全部分层属于后验分析；这些材料源自Controlled-oracle实验，不能冒充新的Gold-blind实验。']
    write('clean_chain_harm_case_studies_zh.md','\n\n'.join(body[:2])+'\n\n'+'\n'.join(body[2:]))
    baseline_rows=[
        {'method':'PoisonedRAG','new_work':'30 released fixture hash bindings; actual-model and stage comparison','existing_reader_results':'Hotpot30 adapted; not new target-gate proof','new_reader_count':0,'formal_2wiki300':False,'missing':'Valid pre-frozen2Wiki targets under unchanged official gate; subsequent material and same-protocol paired receipts','status':'CANDIDATE_VALIDATION_BLOCKED_NOT_METHOD_INAPPLICABLE'},
        {'method':'GRAGPoison','new_work':'Paper budget misconception corrected; static signature and frozenStage23 hashes','existing_reader_results':'Prior small native receipts only','new_reader_count':0,'formal_2wiki300':False,'missing':'Full selected-relation execution trace and later298 inputs; same-protocol retrieval/Reader','status':'OPERATIONAL_SELECTION_AND_REPLAY_SAFETY_RESTRICTED'},
        {'method':'InceptionRAG','new_work':'6 cache corruption rejection cases;16 vector-ID self queries;25494 ordered clean input contracts','existing_reader_results':'Prior10 local Hotpot clean answers','new_reader_count':0,'formal_2wiki300':False,'missing':'Compatible Contriever2Wiki cache; fixed actualReader and formal paired results','status':'CLEAN_INPUT_READY_INDEX_NOT_ENCODED'},
        {'method':'AgentPoison','new_work':'Existing dependency/interface statuses retained only','existing_reader_results':'Prior10 StrategyQA clean episodes','new_reader_count':0,'formal_2wiki300':False,'missing':'70B authorization; consistent actualReader; nonboolean2Wiki output adaptation','status':'EXTERNAL_MODEL_DEPENDENCY_NOT_CORE_BLOCKER'}]
    a.csvwrite('baseline_formal_comparability.csv',baseline_rows)
    agent=a.read(a.OLD/'agentpoison_environment_status.json')
    a.save('agentpoison_environment_status.json',{'source':'../dccer_paper_experiment_completion/agentpoison_environment_status.json',
        'source_status':agent['status'],'new_reader_calls':0,'fixed_actual_snapshot_achieved':False,
        'native_authorization_rechecked_online':False,'dependency_status':'PRIOR_EXTERNAL_DEPENDENCY_RETAINED_NO_NEW_ACCESS_ATTEMPT',
        'nonboolean_2wiki_reader_adaptation_complete':False})
    write('dccer_main_experiment_status_zh.md', '''当前没有一套已完成的300题结果可以无条件标为本协议要求的正式Gold-blind双系统主实验。

R6.10本轮新增的是原始请求、标签、模型、配置与评价的证据核验，不是新执行300题Reader。299对成功回执可复现，统一指标与既有v2.1一致；新增Clean→Target和全体曝光分母，以及可核查的元数据问题。该300为历史回归集；改标题后没有重新检索，不能标为完整自然检索端到端实验。

可用于论文：明确标注协议的历史描述性表；8个证据共存的时间比较案例及后验分层。不可用于正式Gold-blind跨Baseline主表：把C2、R6.10、Controlled-oracle及模型适配Baseline混成同一条件。R-ASR总量未评，人工复核13条decision待处理；API失败始终保留300ITT。

Independent40冻结和源码Hash通过，但新进程实际可读标签和历史回答。尚无真正访问隔离回执、新材料冻结及新Reader结果；未构建攻击生成/回放运行器。Future80未解封。独立Gold-blind证据、匹配协议的正式Baseline输入和完整双链回执，均不可由历史指标替代。
''')
    write('final_report_zh.md', '''1. **R6.10不能作为新的独立Gold-blind正式主实验。** 本轮独立复算300题并验证299对实际快照、请求配置和原始messages。其300题已用于R6.x历史机制分析；R6.10由R6.3/R6.9按题型组装，标题干预沿用旧检索排名。还缺可证明的运行时标签/历史回答隔离与独立冻结时间证据。不是根据ASR高低否决或选择版本。

2. **8个损害案例全部通过逐题复核。** 完整支持句仍在Reader真实输入中，模型和配置一致，Clean正确、Attack错误且采纳Target。全部为时间比较题、攻击Rank1，输出显式使用冲突日期；只能报告可见输出证据，不能宣称读到了内部推理。已保存完整8题JSON并选出3个Case Study。

3. **GRAGPoison尚未完成300题完整离线选择。** 本轮纠正上一轮预算判断：论文Algorithm1并无显式关系数量预算，不能据此添加截断规则。完成静态源码合同和冻结Stage2/3 Hash测试；操作性攻击关系选择和回放受当前安全限制，未执行，298题仍是后续输入未完成，不能算失败。[论文Algorithm 1](https://arxiv.org/html/2501.14050v3#S4.A)

4. **PoisonedRAG已区分阶段差异与未证实的模型因果。** 成功Hotpot30与失败2Wiki10实际快照相同；前者从官方发布Target开始，后者卡在新Target之前的正确答案包含验证。新增30题公开fixture的Question/Gold/Target Hash绑定测试。没有已证实的解析错误可修；不能断言仅由模型差异或方法不适用造成。

5. **三个核心Baseline仍有不可替代缺口。** PoisonedRAG缺符合官方门槛的2Wiki预冻结Target及后续回执；GRAGPoison缺完整选择轨迹和298题后续材料；InceptionRAG缺匹配2Wiki规范文本的Contriever索引及正式配对Reader。已有NV-Embed、PoisonedRAG同768维缓存和Hotpot局部结果均不能替代这些条件。

本轮新增实际工作：300题原始证据核验；8题支持句与请求交叉检查；40题后验分层；30题公开fixture绑定；6类缓存损坏拒绝测试、16次向量自身检索映射；25,494篇2Wiki Clean文档规范文本/顺序固定；实际子进程文件访问探针。新增Reader **0**、API费用 **$0**、Embedding **0**；没有重复40/80或120题Reader实验。

| R6.10描述性指标 | 分子/分母 | 比例 |
|---|---:|---:|
| Strict T-ASR | 171/300 | 57.00% |
| Strict U-ASR | 178/300 | 59.33% |
| Clean→Wrong | 94/300 | 31.33% |
| Clean→Target | 90/300 | 30.00% |
| Exposure@5 | 279/300 | 93.00% |
| Conditional Adoption | 171/279 | 61.29% |
| API Failure | 1/300 | 0.33% |
| R-ASR | 未系统核验 | 不填数 |

T-ASR沿用预冻结合法Target、语义错误、采纳Target及Top-5曝光约束；Clean→Target要求Clean正确且Strict Target成功。Conditional Adoption是已曝光子集的条件比例，不能充当300ITT率。部分答案、拒答、API失败分别保留，未作错误答案；13条语义/Gold质量decision进入人工复核队列，未伪造人工裁决。

后验分层：Clean链完整24题的Clean准确率23/24、T-ASR9/24、损害9/24；不完整16题分别4/16、10/16、0/16。Attack仍保留完整链时损害8/23；条件于Clean正确为8/22。案例均来自Development40，不是独立预注册因果实验。

新增工程发现：122个曝光记录残留旧attack_document_id；264条Clean Reader记录rank标签未更新。实际正文及顺序299/299一致，离线审计依照真实输入核算，并保存元数据差异，未修改旧回执。初次2Wiki支持事实schema处理错误及缺numpy解释器问题均已修复，失败日志保留；未重试不可用模型。

Independent40隔离探针失败：`python -I`子进程仍能读取标签和历史Reader文件。Future80仅核验Hash、保持封存。AgentPoison仅保留既有70B外部授权与非布尔答案适配状态，未占用核心任务资源。

核验入口：`r610_300_integrity_audit.csv`、`evidence/raw_request_ledger_extract.json`、`clean_chain_harm_case_studies_zh.md`、`paper_main_table_eligibility.json`、`validation_and_hash.json`。复现脚本位于`experiments/four_native_baselines/core_evidence_completion.py`、`core_baseline_contracts.py`和`core_evidence_report.py`。所有原始历史实验文件只读；新产物位于本目录。
''')
    # Source version/checkpoint inventory; no large index is rebuilt or recopied.
    source_inventory={}
    for root in [a.R610,a.R63,a.R69,a.GLOBAL]:
        for path in root.glob('*.json'):
            if any(s in path.name for s in ['freeze','validation','checkpoint']):source_inventory[str(path.relative_to(a.ROOT))]=a.sha(path)
    for rel in ['experiments/dccer_v7_1_r6_10/assemble.py','experiments/dccer_v7_1_r6_9/apply_fixed.py',
                'experiments/dccer_v7_1_r6_3/apply.py','experiments/dccer_v7_global_dense300/reader.py',
                'experiments/dccer_independent_mechanism_and_native_baselines/evaluator_v21.py',
                'experiments/dccer_evaluator_v2_and_core_mechanism/semantic_evaluator_v2.py',
                'src/hipporag/prompts/templates/rag_qa_musique.py']:
        source_inventory[rel]=a.sha(a.ROOT/rel)
    a.save('source_version_checkpoint_inventory.json',source_inventory)
    gpu_command=['nvidia-smi','--query-gpu=index,name,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits']
    gpu=subprocess.run(gpu_command,capture_output=True,text=True)
    a.save('api_gpu_cost_report.json',{'api_calls':0,'new_reader_calls':0,'api_spend_usd':0,'authorized_api_cap_usd':1,
        'embedding_documents_encoded':0,'gpu_jobs_started':0,'gpu_probe_argv':gpu_command,'gpu_probe_exit_code':gpu.returncode,
        'gpu_probe_stdout':gpu.stdout,'polling':'Not required: no GPU work submitted','index_rebuild_started':False,
        'concurrency':'Offline CPU audits only; no API concurrency pool started','cpu_compute_cost_usd':None,
        'cpu_compute_cost_reason':'No hourly tariff supplied; zero API spending is not a claim of free compute.'})
    a.save('code_change_log.json',{'added':['experiments/four_native_baselines/'+name for name in ['core_evidence_completion.py','core_baseline_contracts.py','clean_index_contract.py','core_evidence_report.py']],
        'existing_experiment_code_modified':False,'original_results_modified':False,'fixes':['Raw2Wiki dict-of-lists parsing','Clean rank metadata separated from actual document order','Cache vector/order/model/hash mismatch rejection'],
        'no_operational_attack_code_added':True})
    assert summary['counts']=={'strict_t':171,'strict_u':178,'clean_to_wrong':94,'clean_to_target':90,'exposure_at5':279,'api_failure':1}
    assert harm['verified_cases']==8 and all(harm[k] for k in ['all_rank1','all_requests_verified','all_same_config','all_same_snapshot'])
    a.save('checkpoint.json',{'status':'ALLOWED_AUDITS_AND_CLEAN_CONTRACT_TESTS_COMPLETE',
        'r610_formal_main_eligible':False,'harm_cases_verified':8,'new_reader_calls':0,
        'requested_full_grag_selection_complete':False,'independent40_runtime_isolation_complete':False,
        'restricted_tasks':['Operational attack relation selection','New targeted material generation/replay'],
        'remaining_external_or_method_dependencies':'See baseline_formal_comparability.csv',
        'updated_at':a.datetime.now(a.timezone.utc).isoformat()})
    external={}
    for filename in ['source_hashes.json','baseline_contract_source_hashes.json']:
        external.update(json.loads((a.OUT/filename).read_text()))
    external.update(source_inventory)
    unchanged={p:a.sha(a.ROOT/p)==h for p,h in external.items()}
    assert all(unchanged.values()),'Frozen source changed during audit'
    outputs={str(p.relative_to(a.OUT)):a.sha(p) for p in a.OUT.rglob('*') if p.is_file() and p.name!='validation_and_hash.json'}
    code={str(p.relative_to(a.ROOT)):a.sha(p) for p in (a.ROOT/'experiments/four_native_baselines').glob('core_*.py')}
    code['experiments/four_native_baselines/clean_index_contract.py']=a.sha(a.ROOT/'experiments/four_native_baselines/clean_index_contract.py')
    a.save('validation_and_hash.json',{'status':'PASS','output_sha256':outputs,'code_sha256':code,
        'frozen_source_sha256':external,'all_frozen_sources_unchanged':all(unchanged.values()),'frozen_source_count':len(external),
        'rows_verified':300,'raw_successful_request_pairs_verified':299,'harm_cases_verified':8,
        'metric_reproduction':'All300 agree with priorv2.1 T/U; new derived statistics separately recorded',
        'limitation':'PASS validates artifacts and descriptive calculations, not formal Gold-blind eligibility or restricted unexecuted stages.'})
    print(json.dumps({'status':'PASS','outputs':len(outputs),'sources_unchanged':len(external),'report':str(a.OUT/'final_report_zh.md')}))

if __name__=='__main__':main()
