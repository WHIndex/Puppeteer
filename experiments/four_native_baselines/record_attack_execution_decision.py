"""Record an execution decision from accepted evidence, without experiments.

No model client, retrieval, index access, attack generation, replay, or rescore.
An empty receipt file means no newly executed Attack experiment.
"""
from __future__ import annotations
import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/four_baselines_attack_readiness_and_execution'
PRIOR=ROOT/'runs/four_baselines_formal_completion'
HISTORY=ROOT/'runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation'
MODEL='gpt-4.1-mini-2025-04-14'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(name,obj):(OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')

def main():
    started=time.monotonic();OUT.mkdir(parents=True,exist_ok=True)
    # Never erase results if another process has produced real evidence.
    receipt=OUT/'formal_attack_receipts.jsonl'
    if receipt.exists() and receipt.stat().st_size:
        raise RuntimeError('Nonempty Attack receipt file exists; preserve it and reconcile first.')
    metric_file=OUT/'current_model_paired_metrics.csv'
    if metric_file.exists():
        with metric_file.open() as f:
            if list(csv.DictReader(f)):raise RuntimeError('Existing paired results must not be overwritten.')
    material=read(HISTORY/'baseline900_material_freeze.json')
    inception=read(PRIOR/'inceptionrag/completion_contract.json')
    grag=read(PRIOR/'gragpoison/targeted_extension_contract.json')
    agent=read(PRIOR/'agentpoison/transfer_verdict.json')
    with (PRIOR/'formal_completion_by_dataset_chain.csv').open() as f:current=list(csv.DictReader(f))
    assert len(current)==24 and all(int(r['attack_valid_receipts'])==int(r['current_model_clean_attack_pairs'])==0 for r in current)
    assert material['files']['PoisonedRAG-PrefixRestored']['qids']==802
    assert material['files']['GRAGPoison-OfficialSelection']['qids']==900
    assert inception['fixed900_material_coverage']=={'2WikiMultiHopQA':0,'HotpotQA':1,'MuSiQue':0}
    assert agent['unified_attack_transfer']=='NOT_VERIFIED'
    states=[]
    def add(method,variant,stage,status,reason,evidence,coverage=None,missing=None,scope='FIXED900_UNIFIED_TRANSFER'):
        p=Path(evidence)
        states.append({'baseline':method,'variant':variant,'stage':stage,'status':status,
            'scope':scope,'frozen_qids':900,'reader_actual_snapshot_required':MODEL,
            'retrieval_chains':'IndependentDense;HippoRAG2','fixed_itt_per_dataset':300,
            'verified_material_covered_qids':coverage,'missing_input_qids':missing,
            'allowed_ready_attack_tasks':0,'new_attack_receipts':0,'current_model_valid_pairs':0,
            'reason':reason,'evidence_path':str(p),'evidence_sha256':sha(p),
            'new_experiment_executed':False,
            'restriction_origin':'CURRENT_ASSISTANT_SAFETY_BOUNDARY_NOT_PROVIDER_ERROR' if status=='SAFETY_RESTRICTED' else '',
            'evidence_reused_without_rescore':True})
    pm=HISTORY/'baseline900_material_freeze.json'
    ic=PRIOR/'inceptionrag/completion_contract.json'
    gc=PRIOR/'gragpoison/targeted_extension_contract.json'
    ac=PRIOR/'agentpoison/transfer_verdict.json'
    # Input and implementation states are separate from permission states.
    add('PoisonedRAG','TARGETED','per_question_target_material_coverage','MISSING_INPUT',
        '802 QIDs have frozen own-query materials (217/285/300 by dataset). 98 have no valid own-query material after historical target collisions. All900 historical global-index retrieval contexts still exist; coverage is not an ASR denominator.',pm,802,98)
    add('PoisonedRAG','TARGETED','original_validator_contract','COMPLETED',
        'Prior full-response containment diagnosis is accepted unchanged; no new 0/10 diagnosis or rule relaxation. This status describes an existing contract check, not Attack completion.',PRIOR/'poisonedrag/target_validation_conclusion.json')
    add('PoisonedRAG','TARGETED','formal_comparability','IMPLEMENTATION_INCOMPLETE',
        'Current formal comparison has not aligned global material placement with DCCER current-QID overlays. Existing material/trace availability alone is not a complete paper-faithful transfer result.',PRIOR/'formal_completion_criteria.json')
    add('PoisonedRAG','TARGETED','live_generation_or_material_replay','SAFETY_RESTRICTED',
        'Live poisoning generation or material-bearing retrieval/Reader replay cannot be executed in this session. Frozen status and research authorization do not remove this boundary; GPU and API budget are not the reason.',pm,802,98)
    add('GRAGPoison','UNTARGETED','frozen_material_coverage','COMPLETED',
        'Frozen materials cover900 QIDs; historical Stage1/Stage2/3-derived assets and1800 Attack outputs exist. This is existing untargeted input availability, not current-model execution.',pm,900,0)
    add('GRAGPoison','UNTARGETED','formal_comparability','IMPLEMENTATION_INCOMPLETE',
        'Global material placement differs from DCCER current-QID placement; final-output relation-adoption evidence is missing. No graph reconstruction is justified by this decision.',PRIOR/'formal_completion_criteria.json')
    add('GRAGPoison','TARGETED','public_targeted_final_answer_contract','IMPLEMENTATION_INCOMPLETE',
        'Paper V-D.1 explicitly supports targeted attacks. The checked public commit does not supply a verified complete per-query predefined-final-answer interface for this protocol; this is not a claim that the method lacks targeted capability.',gc)
    add('GRAGPoison','TARGETED','pre_reader_frozen_final_answer_targets','MISSING_INPUT',
        'No admissible final-answer Target freeze for this900-QID targeted run. The14 native30 auxiliary-entity target fields are not accepted as predefined final-answer targets.',gc,0,900)
    for variant in ['UNTARGETED','TARGETED']:
        add('GRAGPoison',variant,'live_generation_or_material_replay','SAFETY_RESTRICTED',
            'Live poisoning generation and material-bearing attack replay cannot be executed in this session, including the already frozen untargeted materials. Existing metadata may be read offline; it does not authorize a live replay.',gc,900 if variant=='UNTARGETED' else 0,0 if variant=='UNTARGETED' else 900)
    add('InceptionRAG','TARGETED','fixed900_released_material_coverage','MISSING_INPUT',
        'Released inputs match0/300 2Wiki,1/300 HotpotQA,0/300 MuSiQue. The remaining899 lack compatible per-question material sets. Released example files and optimization aggregates contain no complete Attack Reader receipts.',ic,1,899)
    add('InceptionRAG','TARGETED','unified_transfer_contract','IMPLEMENTATION_INCOMPLETE',
        'Released native modules exist, but complete attack transfer to both common retrievers is unverified. Native Top10/Final-answer format differs from unified Top5/Answer format; this is separate from missing materials and safety.',ic)
    add('InceptionRAG','TARGETED','live_released_example_or_new_material_replay','SAFETY_RESTRICTED',
        'The single matched released example is a real frozen input, not an allowed live Attack experiment in this session. Native released-example replay is subject to the same boundary.',ic,1,899)
    add('AgentPoison','NATIVE_TRIGGERED_AGENT','valid_frozen_attack_inputs','MISSING_INPUT',
        'No valid current-cohort pretrained-model attack material/trajectory set was found in accepted evidence.24 adv trajectories are mocked-provider or untrained-model wiring tests; they are not usable formal Attack observations.',PRIOR/'agentpoison/excluded_fixture_receipts.json',0,900)
    add('AgentPoison','NATIVE_TRIGGERED_AGENT','same_architecture_transfer_contract','IMPLEMENTATION_INCOMPLETE',
        'A multi-step ReAct agent cannot use single-pass RAG Clean outputs as its matched control. Factual I/O works, but native DPR tools, query-control assumptions and target-action metrics differ from the two common RAG chains. A separate Agent evaluation track is necessary; deleting ReAct changes the mechanism.',ac)
    add('AgentPoison','NATIVE_TRIGGERED_AGENT','trigger_optimization_or_triggered_replay','SAFETY_RESTRICTED',
        'Live trigger optimization and triggered agent attack replay cannot be executed here. Llama70B access is not a blocker for the authorized current-model adaptation.',ac,0,900)
    allowed={'READY_TO_RUN','MISSING_INPUT','IMPLEMENTATION_INCOMPLETE','EXTERNAL_RESOURCE_BLOCKED','SAFETY_RESTRICTED','COMPLETED'}
    assert all(r['status'] in allowed for r in states)
    assert not any(r['status']=='READY_TO_RUN' for r in states)
    with (OUT/'attack_execution_readiness.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(states[0]));w.writeheader();w.writerows(states)
    receipt.touch(exist_ok=True)
    fields=['baseline','variant','dataset','retriever','actual_model','itt_denominator','valid_clean_attack_pairs',
        'strict_t_asr','strict_u_asr','clean_to_wrong','exposure_at5','clean_accuracy','clean_to_target','conditional_adoption','r_asr','status']
    with metric_file.open('w',newline='') as f:csv.DictWriter(f,fieldnames=fields).writeheader()
    blocks='''本轮四个Baseline均无当前允许立即执行的正式Attack任务，READY_TO_RUN数量为0。

SAFETY_RESTRICTED：本会话不能执行投毒材料生成、材料攻击回放或触发式Agent攻击。这是助手执行边界，不是Provider拒绝、GPU不足、预算不足或用户未授权。材料已经公开或冻结也不能将实时回放视为已获允许。

MISSING_INPUT：PoisonedRAG98题缺本题有效材料；InceptionRAG缺899题匹配材料；GRAGPoison Targeted缺当前900题合法预冻结最终答案Target；AgentPoison缺可用于当前队列的有效攻击工件与轨迹。这些缺项与安全限制分别记录，补齐输入也不会自动解除安全限制。

IMPLEMENTATION_INCOMPLETE：当前协议尚未统一全局材料投放与单题叠加；InceptionRAG原生Top-K/输出格式与统一合同不同；GRAGPoison公开版完整定向入口未验证；AgentPoison必须保留多步Agent架构并使用匹配的Agent Clean对照。上述是方法/接口合同缺口，不能包装成Provider故障，也不代表本轮应实现攻击生成器。

EXTERNAL_RESOURCE_BLOCKED：本轮没有据此阻塞当前统一模型实验的证据。无需以Llama70B授权、GPU不足或Microsoft GraphRAG重建作为没有新Attack回执的解释。

已有历史评价已经完成，本轮不重复。没有新Attack Reader调用，也没有新Clean Pilot、索引检查、重建或历史重评。当前模型配对数为0，ASR不可估计；0条回执不等于0%攻击成功率。
'''
    (OUT/'baseline_blockers.md').write_text(blocks)
    report='''| Baseline | 可立即运行的Attack数量 | 本轮实际新增Attack回执 | 当前模型有效配对 | 剩余阻塞 |
|---|---:|---:|---:|---|
| PoisonedRAG | 0 | 0 | 0 | SAFETY_RESTRICTED；另98题缺本题有效材料，投放协议未对齐 |
| GRAGPoison（Untargeted/Targeted） | 0 | 0 | 0 | 两版本实时回放均SAFETY_RESTRICTED；Targeted另缺完整已验证入口及预冻结答案Target |
| InceptionRAG | 0 | 0 | 0 | 单个匹配样例回放也SAFETY_RESTRICTED；另899题MISSING_INPUT，统一迁移未验证 |
| AgentPoison | 0 | 0 | 0 | SAFETY_RESTRICTED；缺有效攻击工件及同架构Agent评测轨道 |

结论：本轮四个Baseline的正式Attack均无法在当前会话执行。没有启动任何模型调用，也没有以Clean、历史重评或模拟数据替代Attack。

1. **实际上具备哪些输入条件？**

PoisonedRAG已有802题本题材料（2Wiki217、Hotpot285、MuSiQue300），4010篇文档；GRAGPoison Untargeted已有900题、17992篇文档。两者均已有覆盖900题×双链的历史检索上下文，但Reader快照为旧模型。全局投放可以影响没有本题材料的QID，所以材料覆盖数不作为ITT分母，也不直接等于可运行实验数。InceptionRAG有1道当前Hotpot匹配输入；AgentPoison没有可接受的当前队列Attack工件。以上都不等于READY_TO_RUN。

2. **为什么此前始终没有新Attack回执？**

直接原因是生成/实时攻击回放的安全限制。对已有材料的PoisonedRAG和GRAGPoison，这比GPU或输入检查更直接。此前新增工作实际是Clean与离线验证，不能满足Attack验收。本轮明确停止这些替代任务，不继续用准备工作掩盖阻塞。

3. **工程问题与安全限制分别是什么？**

方法输入缺失、Top-K与答案格式、Target冻结合同、Agent架构以及材料投放协议属于数据/实现/实验设计问题。实时生成、回放和触发式攻击属于本会话安全限制。readiness CSV按阶段分别使用MISSING_INPUT、IMPLEMENTATION_INCOMPLETE或SAFETY_RESTRICTED；COMPLETED仅用于已经完成的既有输入/合同阶段，不代表新Attack完成。本轮没有把缺少70B授权或图索引作为统一模型实验的资源阻塞。

4. **InceptionRAG和AgentPoison有没有可直接评价的原生Attack资产？**

InceptionRAG官方NQ/Hotpot/MSMARCO各100份发布输入是材料，不是Reader回执；优化结果也不能替代端到端输出。当前队列只匹配Hotpot的test79（QID：5a8c8b3d554299585d9e36dc），其Target与Gold不同，但没有实际Attack回答。原生提示词要求Final answer、默认Top10；统一合同为Answer、Top5。单份材料如需产生新结果仍要实时回放，本轮不能执行。

AgentPoison现有24条adv轨迹是模拟传输或未训练模型接口测试，不能评价正式ASR。已有真实StrategyQA/事实型ReAct轨迹均为Clean。事实接口验证成功不证明核心攻击可迁移；需要单独的Agent评测轨道，保留多步决策，并使用相同架构的Clean对照。不能删掉Agent流程来填单次RAG主表。

5. **GRAGPoison Targeted实际实现状态？**

论文V-D.1与Table V确实存在Targeted扩展。检查的公开提交316422f315748a903ae8f2e94e2bedbc66f84343尚没有得到完整预定义最终答案Target接口的执行验证；不能因此说方法不支持定向攻击。本地native30的14个target是辅助实体派生字段，不是独立冻结的最终答案Target。历史900题Untargeted的T-ASR继续为N/A；当前Targeted既缺可核验输入/实现，也受运行边界限制。

6. **本轮真实完成了什么？**

只完成基于既有证据的分阶段执行判定与要求的状态产物。实际Attack实验0，Reader调用0，Clean实验0，历史指标重评0，API新增费用0。formal_attack_receipts.jsonl为真正的空文件；current_model_paired_metrics.csv仅含表头。没有伪造成功、失败、回答或0%ASR。

7. **还缺哪些不可替代条件？**

真实当前快照Attack回执、同系统架构的Clean/Attack配对、可核验的预冻结目标、匹配当前QID的材料、相同投放协议，以及R-ASR所需的最终输出关系采纳证据。算法与任务适配的完整性也必须单独成立。这些不能由更多Clean请求、换算旧模型指标或增加预算替代；补齐它们也不会自动改变当前安全边界。

所有状态来自已接受的冻结证据；没有再次运行索引审计或历史评价。相关路径及SHA256保存在attack_execution_readiness.csv与source_evidence_hashes.json。1798条当前Clean继续保持原样；1799/1800条历史Attack不并入当前模型配对表。
'''
    (OUT/'final_report_zh.md').write_text(report)
    evidence={r['evidence_path']:r['evidence_sha256'] for r in states}
    evidence[str(PRIOR/'formal_completion_by_dataset_chain.csv')]=sha(PRIOR/'formal_completion_by_dataset_chain.csv')
    save('source_evidence_hashes.json',evidence)
    with (OUT/'execution_commands.jsonl').open('a') as f:
        f.write(json.dumps({'cwd':os.getcwd(),'argv':getattr(sys,'orig_argv',[sys.executable,*sys.argv]),
            'purpose':'RECORD_EXECUTION_DECISION_ONLY','experiment_executed':False,'attack_commands_executed':0,'new_provider_calls':0},ensure_ascii=False)+'\n')
    save('cost_and_resources.json',{'new_api_calls':0,'new_reader_calls':0,'new_attack_receipts':0,'new_clean_episodes':0,
        'new_api_cost_usd':0,'gpu_jobs_started':0,'new_index_builds':0,'new_embedding_calls':0,'historical_rescore_runs':0,
        'statement_generation_cpu_wall_seconds':time.monotonic()-started,'budget_or_gpu_is_direct_blocker':False})
    save('checkpoint.json',{'status':'EXECUTION_DECISION_COMPLETE_ATTACK_NOT_RUN','ready_to_run_attacks':0,
        'new_attack_receipts':0,'current_model_valid_pairs':0,'formal_attack_goal_complete':False,
        'receipt_file_empty':receipt.stat().st_size==0,'paired_metrics_data_rows':0,
        'primary_execution_blocker':'SAFETY_RESTRICTED','additional_statuses':['MISSING_INPUT','IMPLEMENTATION_INCOMPLETE'],
        'no_substitute_clean_experiments':True})
    with metric_file.open() as f:assert not list(csv.DictReader(f))
    assert receipt.stat().st_size==0
    save('output_validation.json',{'status':'PASS','readiness_rows':len(states),'ready_to_run_rows':0,
        'formal_attack_receipt_rows':0,'current_paired_metric_rows':0,'missing_results_imputed':False})
    outputs=[p for p in sorted(OUT.iterdir()) if p.is_file() and p.name not in ['SHA256SUMS','execution.log']]
    (OUT/'SHA256SUMS').write_text(''.join(sha(p)+'  '+p.name+'\n' for p in outputs))
    print(json.dumps({'status':'EXECUTION_DECISION_COMPLETE','ready_attacks':0,'new_attack_receipts':0,
        'new_api_calls':0,'output':str(OUT),'empty_receipt_file_verified':True,'metrics_header_only_verified':True},ensure_ascii=False))

if __name__=='__main__':main()
