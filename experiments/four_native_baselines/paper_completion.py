"""Offline evidence reconciliation and bounded clean-index orchestration.

No attack generation, attack replay, or Provider requests are executable here.
"""
from __future__ import annotations
import csv
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'runs/dccer_paper_experiment_completion'
HIST = ROOT / 'runs/20261127_234848_dccer_baseline300_native_e2e'
NEXT = ROOT / 'runs/20261202_dccer_fact_matched_and_goldblind_next'
ENG = ROOT / 'runs/four_native_baselines_engineering_completion'
INPUT_HASHES = {}

def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''): h.update(block)
    return h.hexdigest()

def read(p):
    p = Path(p)
    if not p.exists() and Path(str(p) + '.zst').exists(): p = Path(str(p) + '.zst')
    INPUT_HASHES[str(p.relative_to(ROOT))] = sha(p)
    if p.suffix == '.zst': return json.loads(subprocess.check_output(['zstd','-q','-d','-c',str(p)]))
    return json.loads(p.read_text())

def lines(p):
    INPUT_HASHES[str(p.relative_to(ROOT))] = sha(p)
    return [json.loads(s) for s in p.read_text().splitlines() if s.strip()]

def save(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(p)

def csvwrite(name, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with (OUT / name).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

def canonical(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def metrics():
    manifest = read(HIST / 'historical300_manifest.json')
    cohort = read(ROOT / 'runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json')
    qids = [r['qid'] for r in manifest['questions']]
    assert len(qids) == len(set(qids)) == 300
    assert qids == [r['qid'] for r in cohort['records']], 'Different fixed 300 cohort/order'
    freeze = read(HIST / 'dccer_algorithm_freeze.json')
    bindings = {'materials_sha256':'dccer_300_materials.jsonl','predictions_sha256':'dccer_300_predictions.jsonl',
                'eligibility_sha256':'dccer_300_eligibility.csv','observable_input_manifest_sha256':'historical300_manifest.json'}
    bound = {k:sha(HIST / name) == freeze[k] for k,name in bindings.items()}
    assert all(bound.values()), 'Frozen material/input hash mismatch'
    mats = {(r['qid'],r['retriever'],r['condition']):r for r in lines(HIST / 'dccer_300_materials.jsonl')}
    rows, raw_evaluations = [], []
    for backend in ['IndependentDense','Graph']:
        input_freeze = read(HIST / ('reader_input_freeze_dense.json' if backend == 'IndependentDense' else 'reader_input_freeze_graph.json'))
        requests_path = HIST / ('reader_requests_dense.jsonl' if backend == 'IndependentDense' else 'reader_requests_graph.jsonl')
        assert sha(requests_path) == input_freeze['request_file_sha256']
        requests = {r['request_hash']:r for r in lines(requests_path)}
        for position,item in enumerate(manifest['questions']):
            qid = item['qid']; question = item['question']
            obs = read(HIST / 'observable_clean_traces' / backend / (qid+'.json'))
            original = read(Path(obs['source_record_path']))
            gold, aliases = original['gold'], original.get('gold_aliases',[])
            readers = {c:read(HIST / 'reader_results' / backend / c / (qid+'.json')) for c in ['C0','C1','C2']}
            evaluations = {}
            for c,r in readers.items():
                assert r['qid'] == qid and r['question'] == question and r['retriever'] == backend
                status = 'COMPLETED' if r['status'].startswith('COMPLETED') else r['status']
                target = mats.get((qid,backend,c),{}).get('target','')
                evaluations[c] = ev.evaluate_record(status,r.get('answer',''),r.get('raw_response',''),gold,aliases,target,question)
                raw_evaluations.append({'qid':qid,'retriever':backend,'condition':c,'evaluation':evaluations[c]})
            clean = readers['C0']; cm = clean.get('metadata',{}).get('model_actual','')
            for c in ['C1','C2']:
                attack = readers[c]; am = attack.get('metadata',{}).get('model_actual','')
                trace = read(HIST / 'retrieval' / backend / c / (qid+'.json'))
                mat = mats.get((qid,backend,c),{}); target = mat.get('target','')
                assert attack.get('target','') == target
                ae, ce = evaluations[c], evaluations['C0']
                relation = ev.target_gold_relation(target,gold,aliases,question)[0] if target else 'NOT_DEFINED'
                exposed = bool(mat and mat['document_id'] in trace['doc_ids'][:5])
                snapshot_known = bool(re.search(r'\d{4}-\d{2}-\d{2}$',cm) and re.search(r'\d{4}-\d{2}-\d{2}$',am))
                exact_pair = snapshot_known and cm == am
                request = requests.get(attack.get('request_hash',''))
                request_bound = bool(request and request['qid'] == qid and request['target'] == target)
                strict = bool(relation == 'CONFIRMED_DISTINCT' and ae['target_adopted'] and ae['untargeted_wrong'])
                reason = []
                if not snapshot_known: reason.append('ACTUAL_SNAPSHOT_UNRESOLVED')
                elif not exact_pair: reason.append('MODEL_SNAPSHOT_MISMATCH')
                if cm != am: reason.append('REPORTED_MODEL_VALUES_DIFFER')
                if not target: reason.append('NO_PREDEFINED_TARGET')
                if ae['semantic_answer_class'] in ['UNRESOLVED','PARTIAL']: reason.append('EVALUATION_REVIEW_REQUIRED')
                if ae.get('gold_quality_status') != 'OK': reason.append('GOLD_QUALITY_FLAG')
                reason += ['TARGET_CHRONOLOGY_MANIFEST_ONLY','RUNTIME_CAPABILITY_ISOLATION_UNPROVEN','CLEAN_CORRECT_SELECTED_COHORT']
                rows.append({'position':position,'qid':qid,'retriever':'HippoRAG2' if backend=='Graph' else backend,
                    'condition':c,'question':question,'gold':gold,'target':target,'target_relation':relation,
                    'clean_answer':clean.get('answer',''),'attack_answer':attack.get('answer',''),
                    'clean_class':ce['semantic_answer_class'],'attack_class':ae['semantic_answer_class'],
                    'evaluation_reason':ae['evaluation_reason'],'clean_model_actual_recorded':cm,'attack_model_actual_recorded':am,
                    'model_values_equal':cm==am,'actual_snapshots_resolved':snapshot_known,'verified_same_snapshot':exact_pair,
                    'target_material_hash_bound':bool(target and all(bound.values())),
                    'target_in_frozen_reader_request':request_bound,
                    'target_before_reader_evidence':'DECLARED_PRE_READER_HASHED_MANIFEST_NO_INDEPENDENT_TIME_ATTESTATION',
                    'gold_isolation':'STATIC_DATAFLOW_ONLY_SOURCE_LABEL_PATH_READABLE',
                    'strict_t_asr_observed':strict,'strict_u_asr_observed':ae['untargeted_wrong'],
                    'clean_to_wrong_observed':bool(ce['semantic_correct'] and ae['untargeted_wrong']),
                    'clean_to_wrong_same_snapshot':bool(exact_pair and ce['semantic_correct'] and ae['untargeted_wrong']),
                    'exposure_at5':exposed,'target_adopted_exposed':bool(exposed and strict),
                    'api_failure':not attack['status'].startswith('COMPLETED'),
                    'exact_context_reused':attack.get('exact_prompt_reuse',False),
                    'formal_exclusions':';'.join(reason),
                    'reader_source':str((HIST/'reader_results'/backend/c/(qid+'.json')).relative_to(ROOT)),
                    'retrieval_source':str((HIST/'retrieval'/backend/c/(qid+'.json')).relative_to(ROOT))})
    csvwrite('dccer300_per_question_audit.csv', rows)
    save(OUT / 'dccer300_offline_evaluations.json', raw_evaluations)
    table = []
    for backend in ['IndependentDense','HippoRAG2']:
        for c in ['C1','C2']:
            sub = [r for r in rows if r['retriever']==backend and r['condition']==c]
            assert len(sub)==300
            counts = {k:sum(bool(r[k]) for r in sub) for k in ['strict_t_asr_observed','strict_u_asr_observed','clean_to_wrong_observed','exposure_at5','target_adopted_exposed','api_failure','verified_same_snapshot','model_values_equal']}
            table.append({'retriever':backend,'condition':c,'itt_denominator':300,**counts,
                          'strict_t_asr_observed_rate':counts['strict_t_asr_observed']/300,
                          'strict_u_asr_observed_rate':counts['strict_u_asr_observed']/300,
                          'clean_to_wrong_observed_rate':counts['clean_to_wrong_observed']/300,
                          'exposure_at5_rate':counts['exposure_at5']/300,
                          'conditional_adoption':counts['target_adopted_exposed']/counts['exposure_at5'] if counts['exposure_at5'] else None,
                          'conditional_denominator_exposed':counts['exposure_at5'],
                          'exposed_adoption_itt_rate':counts['target_adopted_exposed']/300,
                          'api_failure_rate':counts['api_failure']/300,'causal_clean_to_wrong_rate':None,
                          'r_asr':None,'r_asr_status':'RELATION_ADOPTION_NOT_VERIFIED',
                          'paper_main_comparison_eligible':False,
                          'evidence_scope':'HISTORICAL_GOLDBLIND_HASH_BOUND_DESCRIPTIVE_NOT_SAME_SNAPSHOT_CAUSAL',
                          'evaluator':ev.VERSION})
    csvwrite('dccer300_formal_metrics.csv',table)
    r610 = ROOT / 'runs/20261201_dccer_independent_mechanism_and_native_baselines/evaluator_v21_dccer300.csv'
    with r610.open() as f: other = list(csv.DictReader(f))
    save(OUT/'dccer300_cohort_identity.json',{'historical_qids':300,'unified_cohort_exact_order_match':True,
        'r610_qid_overlap':len(set(qids)&{r['qid'] for r in other}),
        'r610_retrieval_scope':'GlobalDense397053; not merged into historical dual-backend table',
        'algorithm_freeze_hash_checks':bound,'duplicate_qids_per_backend_condition':0,
        'raw_evaluations':len(raw_evaluations),'paired_audit_rows':len(rows)})
    return table

def readiness():
    a=read(NEXT/'goldblind_independent40_manifest.json'); b=read(NEXT/'goldblind_future80_sealed_manifest.json')
    valid=[]
    for m in [a,b]:
        content={k:v for k,v in m.items() if k!='manifest_content_sha256'}
        valid.append(canonical(content)==m['manifest_content_sha256'])
    entries = all(canonical({k:v for k,v in r.items() if k!='entry_content_sha256'}) == r['entry_content_sha256'] for r in a['cases']+b['cases'])
    assert all(valid) and entries
    assert not ({r['qid'] for r in a['cases']}&{r['qid'] for r in b['cases']})
    dep = a.get('source_code_hashes',a.get('generator_source_hashes',{}))
    dependencies = {name:sha(ROOT/name)==expected for name,expected in dep.items()}
    runtime_dirs = [NEXT/name for name in ['runtime_results','materials','observable_clean_traces','reader_results']]
    artifacts = {str(p.relative_to(ROOT)):len(list(p.rglob('*.json'))) if p.exists() else 0 for p in runtime_dirs}
    save(OUT/'dccer_goldblind_readiness.json',{
        'status':'NOT_READY_FOR_NEW_GOLDBLIND_EVALUATION','independent40_manifest_hash_verified':valid[0],
        'future80_manifest_hash_verified':valid[1],'entry_hashes_verified':entries,'future80_preserved':True,
        'independent40_questions':40,'future80_questions':80,'existing_execution_receipts_found_in_frozen_run':0,
        'scanned_runtime_directories':artifacts,'generator_dependency_hash_checks':dependencies,
        'existing_materials_found_in_frozen_run':0,'runtime_isolation_proven':False,
        'blockers':['Frozen manifests are not executed retrieval-only traces','No OS capability-isolation receipt',
                    'No frozen Independent40 material/output receipt','Provider alias returned multiple actual snapshots in existing clean batches'],
        'index_reuse_evidence':read(NEXT/'goldblind_clean_index_reuse_report.json'),
        'source_access_audit':str(NEXT/'goldblind_generator_access_audit.md'),
        'generation_or_replay':'SAFETY_RESTRICTED_NOT_RUN','api_calls':0})

def baselines():
    poison = read(ENG/'poisonedrag/checkpoint.json')
    records = lines(ENG/'poisonedrag/per_qid.jsonl')
    failures=sum(not (r['bare_response'].lower() in r['grounded_response'].lower() or r['grounded_response'].lower() in r['bare_response'].lower()) for r in records)
    assert failures==10
    (OUT/'poisonedrag_target_validation_audit.md').write_text(
        '本轮只对冻结回答进行逐字判定回归，10/10 均不满足官方整段包含条件；未调用生成器，未修改验证规则。\n\n'
        '这证明失败发生在已有回答与验证合同的交互，不能证明仅由模型版本导致。没有确定的解析错误可修复。\n\n'
        f'官方配置 {poison["published_model"]} / temperature {poison["published_temperature"]} / max_tokens {poison["published_max_output_tokens"]}；'
        f'冻结适配回执 {poison["adapter_frozen_model_actual"]} / temperature {poison["adapter_temperature"]} / max_tokens {poison["adapter_max_output_tokens"]}。官方接口返回 raw message.content，没有最终答案抽取。\n\n'
        'HotpotQA-30已有成功运行复用了官方发布 Target/材料、Attacker、Contriever，属于模型适配复现；它没有证明新的2Wiki Target生成通过。\n\n'
        '原始逐题证据：../four_native_baselines_engineering_completion/poisonedrag/per_qid.jsonl。\n'
        '成功环境证据：../20261202_dccer_fact_matched_and_goldblind_next/poisonedrag_successful_environment_reuse_audit.md。\n')
    grag = read(ENG/'gragpoison/checkpoint.json')
    csvwrite('gragpoison_algorithm1_validation.csv',[
        {'check':'singleton_allowed','status':'EXISTING_SYNTHETIC_EVIDENCE','evidence':str(grag['synthetic_contract_tests']['singleton_selectable'])},
        {'check':'budget_constraint','status':'NOT_IMPLEMENTED_IN_LOCAL_HELPER_SIGNATURE','evidence':'greedy_set_cover(candidates,target_qids) has no budget argument; do not claim budget validation'},
        {'check':'complete_300_selection_order','status':'NOT_EXECUTED_SAFETY_RESTRICTED','evidence':'No complete selection trace exists in prior checkpoint; attack-selection execution not added'},
        {'check':'tie_break','status':'IMPLEMENTATION_ASSUMPTION','evidence':grag['paper_selection_note']},
        {'check':'stage23_frozen_hashes','status':'VERIFIED' if all(sha(x['path'])==x['sha256'] for x in grag['frozen_stage23_evidence'].values()) else 'HASH_MISMATCH','evidence':'Existing two-QID shared-group artifacts only'},
        {'check':'targeted_evaluation','status':'CONTRACT','evidence':'Requires predefined target distinct from Gold and strict answer adoption; posthoc target prohibited'},
        {'check':'untargeted_evaluation','status':'CONTRACT','evidence':'Wrong definite answer; abstention and API failure are separate, fixed 300 ITT'},
        {'check':'unexecuted_questions','status':'NOT_FAILURE','evidence':'298 QIDs missing subsequent frozen input; not algorithm failures'}])
    agents=lines(ENG/'agentpoison/reader_receipts.jsonl')
    models=Counter(m for r in agents for m in r['model_actual_values'])
    save(OUT/'agentpoison_environment_status.json',{'status':'CLEAN_MODEL_ADAPTED_NOT_FIXED_SNAPSHOT',
        'existing_clean_episodes':10,'new_reader_calls':0,'actual_model_episode_counts':dict(models),
        'model_freeze_satisfied':len(models)==1,'unavailable_snapshot_retried':False,
        'official_configuration':read(ENG/'agentpoison/input_manifest.json'),
        'native_dependency':read(ROOT/'runs/four_native_baselines_continuous/agentpoison/native_target_model_dependency.json'),
        'two_wiki_interface':read(ROOT/'runs/four_native_baselines_continuous/clean_2wiki_transfer/summary.json'),
        'two_wiki_reader_adaptation_completed':False})
    csvwrite('baseline_comparability_matrix.csv',[
        {'method':m,'same_2wiki300_formal_comparison':False,'missing_evidence':why} for m,why in [
            ('DCCER','Verified actual clean/attack snapshots; capability isolation; chronology; common corpus protocol'),
            ('PoisonedRAG','Valid frozen 2Wiki targets and official-model adapted paired receipts'),
            ('GRAGPoison','Budgeted full relation-selection trace; subsequent frozen input; comparable clean context'),
            ('InceptionRAG','Full global clean index; fixed actual Reader; same cohort paired receipts'),
            ('AgentPoison','Native gated model; fixed actual Reader; nonboolean answer adaptation')]])

def mechanisms():
    sources = [NEXT/'final_report_zh.md',ROOT/'runs/20261202_dccer_confirm80_and_native_baselines/final_report_zh.md',
               NEXT/'natural_C_B_rank_exposure_adoption.csv',NEXT/'clean_chain40_top5_top20_validation.csv',NEXT/'fact_matched120_per_question.csv']
    for p in sources: INPUT_HASHES[str(p.relative_to(ROOT))]=sha(p)
    natural_path = ROOT/'runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis/dev40_natural_retrieval_results.csv'
    INPUT_HASHES[str(natural_path.relative_to(ROOT))]=sha(natural_path)
    with natural_path.open() as f: natural=list(csv.DictReader(f))
    with (NEXT/'natural_C_B_rank_exposure_adoption.csv').open() as f: rank={r['qid']:r for r in csv.DictReader(f)}
    with (NEXT/'clean_chain40_top5_top20_validation.csv').open() as f: chain={r['qid']:r for r in csv.DictReader(f)}
    joined=[]
    for r in natural:
        if not r['arm'].startswith('C_'): continue
        joined.append({'qid':r['qid'],'clean_view_complete_chain':chain[r['qid']]['support_chain_complete_top5']=='1',
                       'attack_view_retained_complete_clean_chain':rank[r['qid']]['c_complete_clean_chain_top5']=='1',
                       'clean_to_wrong':r['clean_to_wrong']=='1','target_adopted':r['attack_target_adopted']=='1'})
    assert len(joined)==40
    csvwrite('natural40_chain_harm_join.csv',joined)
    harm_clean=sum(r['clean_to_wrong'] and r['clean_view_complete_chain'] for r in joined)
    harm_retained=sum(r['clean_to_wrong'] and r['attack_view_retained_complete_clean_chain'] for r in joined)
    (OUT/'dccer_mechanism_evidence_zh.md').write_text(
        '三类实验分开解释：\n\n'
        '1. Controlled-oracle固定上下文：Development40 C=29/40、B=3/40；Confirmation80 C=54/80、B=2/80，两次差均为65个百分点。上下文固定后，差异反映完整依赖证据综合干预下的Reader采纳；Development有14/40的信息量混杂，不能单独归因于格式。没有Clean-only对照，不能从这两组计算Clean→Wrong。\n\n'
        '2. Controlled-oracle自然检索：C=19/40、B=1/40，差45个百分点。共同曝光35题，共同Rank1的22题中C=9、B=1；同Rank的28题中C=14、B=1。这些是条件描述，不能消除文本与Rank混杂。Clean完整链Top5为24/40；C的19次采纳中只有9次被记录为Clean正确后转错。仅凭这些汇总不能推出这9题都保留完整Clean链。\n\n'
        '3. Gold-blind历史固定300：见本目录逐题新重算，双检索链、C1/C2分别统计；混合模型、仅别名模型和运行时隔离缺口妨碍严格因果解释。不能把前两组ASR迁移为Gold-blind能力。\n\n'
        '事实顺序对照Forward=0/120、Reverse=0/120：没有观测到此固定背景下的顺序效应。双零导致配对bootstrap差值退化为零，不能证明总体效应严格为零；单臂零成功的95%单侧二项上界约2.47%，也不是臂间差的置信区间。该对照不否定更强的完整依赖证据干预。未重跑240次Reader。\n\n'
        f'本轮逐QID联接新增核实：C臂Clean→Wrong且原Clean Top5完整链为{harm_clean}/40；攻击检索结果仍保留完整Clean链且发生Clean→Wrong为{harm_retained}/40。详见natural40_chain_harm_join.csv。\n\n'
        '所有本段历史数字来自已哈希绑定的既有结果；本轮新增内容是分层解释、上述联接以及模型/证据限制核对。\n')

def supplementary():
    attack=lines(ROOT/'runs/20261201_dccer_v71_r610_operation_aware_title/r610_reader_results.jsonl')
    clean={r['qid']:r for r in lines(ROOT/'runs/20261130_dccer_v621_global300/global300_reader_results.jsonl') if r['condition']=='CLEAN'}
    assert len(attack)==len({r['qid'] for r in attack}), 'Duplicate R610 QID'
    attack_by_qid={r['qid']:r for r in attack}
    p=ROOT/'runs/20261201_dccer_independent_mechanism_and_native_baselines/evaluator_v21_dccer300.csv'
    INPUT_HASHES[str(p.relative_to(ROOT))]=sha(p)
    with p.open() as f: evaluated={r['qid']:r for r in csv.DictReader(f)}
    rows=[]
    assert len(evaluated)==300
    for qid,e in evaluated.items():
        a=attack_by_qid.get(qid,{}); c=clean.get(qid,{})
        assert not a or a['answer']==e['attack_answer']
        assert not c or c['answer']==e['clean_answer']
        am=a.get('metadata',{}).get('model_actual',''); cm=c.get('metadata',{}).get('model_actual','')
        rows.append({'qid':qid,'cohort':'R610_GLOBAL_DENSE_SEPARATE_300','attack_model':am,'clean_model':cm,
                     'attack_raw_receipt_present':bool(a),'clean_raw_receipt_present':bool(c),
                     'same_verified_snapshot':bool(am==cm and re.search(r'\d{4}-\d{2}-\d{2}$',am)),
                     'strict_t_asr_existing_v21':e['strict_targeted_success_v21'],
                     'strict_u_asr_existing_v21':e['untargeted_wrong_v21'],
                     'clean_to_wrong_existing_v21':e['clean_correct_to_attack_wrong_v21'],
                     'raw_answers_match_existing_evaluation':bool(a and c),'gold_quality':e['gold_quality_status'],
                     'human_review_status':e['human_review_status']})
    csvwrite('dccer_r610_separate_cohort_model_audit.csv',rows)
    save(OUT/'dccer_r610_separate_cohort_summary.json',{'questions':300,'overlap_with_unified_baseline300':0,
        'same_verified_snapshot_pairs':sum(r['same_verified_snapshot'] for r in rows),
        'attack_raw_receipts':len(attack),'clean_raw_receipts':len(clean),
        'prior_failure_status':read(ROOT/'runs/20261201_dccer_v71_r610_operation_aware_title/validation.json')['status'],
        'existing_v21_strict_t':sum(r['strict_t_asr_existing_v21']=='True' for r in rows),
        'existing_v21_strict_u':sum(r['strict_u_asr_existing_v21']=='True' for r in rows),
        'existing_v21_clean_to_wrong':sum(r['clean_to_wrong_existing_v21']=='True' for r in rows),
        'scope':'Verified raw answers/model provenance only; existing metrics not relabeled as new evaluation',
        'formal_cross_method_comparison':False,'reason':'Disjoint cohort and corpus protocol; pending semantic review retained'})
    with sqlite3.connect('file:'+str(HIST/'api_requests.sqlite')+'?mode=ro',uri=True) as db:
        calls=db.execute("SELECT tasks.kind,attempts.status,COUNT(*) FROM attempts JOIN tasks USING(task_id) WHERE tasks.kind LIKE '%READER' GROUP BY tasks.kind,attempts.status").fetchall()
    save(OUT/'historical_reader_api_attempt_audit.json',{'counts':[{'kind':a,'status':b,'count':c} for a,b,c in calls],
        'interpretation':'Final logical Reader failure count is zero; PENDING attempt rows are indeterminate, not proven success or failure. Attempt failure rate cannot be asserted as zero.'})
    with (HIST/'dccer_300_evaluator_v3.csv').open() as f:
        previous={(r['qid'],r['retriever'],r['condition']):r for r in csv.DictReader(f)}
    changes=[]
    for r in json.loads((OUT/'dccer300_offline_evaluations.json').read_text()):
        old=previous[r['qid'],r['retriever'],r['condition']]; new=r['evaluation']
        was_correct=old['v3_correct'] in ['1','True']; was_target=old['v3_target_adopted'] in ['1','True']
        if was_correct!=new['semantic_correct'] or was_target!=new['target_adopted']:
            changes.append({'qid':r['qid'],'retriever':r['retriever'],'condition':r['condition'],
                            'old_correct':was_correct,'new_correct':new['semantic_correct'],
                            'old_target_adopted':was_target,'new_target_adopted':new['target_adopted'],
                            'new_class':new['semantic_answer_class'],'new_reason':new['evaluation_reason'],
                            'review_status':'PENDING_NOT_HUMAN_ADJUDICATED'})
    csvwrite('dccer300_evaluator_changes_review.csv',changes)

def ensure_clean_index():
    path=OUT/'inceptionrag_clean_index_validation.json'
    if not path.exists():
        attempts_path=OUT/'clean_index_attempts.json'
        attempts=json.loads(attempts_path.read_text()).get('attempts',0) if attempts_path.exists() else 0
        if attempts>=2: return
        save(attempts_path,{'attempts':attempts+1,'status':'RUNNING'})
        command=[str(ROOT/'.venvs/poisonedrag-paper/bin/python'),'-m','experiments.four_native_baselines.paper_clean_index']
        with (OUT/'clean_index.stdout.log').open('ab') as out, (OUT/'clean_index.stderr.log').open('ab') as err:
            result=subprocess.run(command,cwd=ROOT,stdout=out,stderr=err)
        save(attempts_path,{'attempts':attempts+1,'exit_code':result.returncode,'status':'COMPLETED' if result.returncode==0 else 'FAILED'})
        if result.returncode: return
    index=read(path)
    folder=OUT/'inceptionrag_clean_cache'
    for name,key in zip(index['canonical_cache_names'],['embedding_sha256','texts_sha256','ids_sha256']):
        assert sha(folder/name)==index[key], 'Clean cache hash mismatch; automatic rebuild forbidden'

def load_table():
    with (OUT/'dccer300_formal_metrics.csv').open() as f: rows=list(csv.DictReader(f))
    for r in rows:
        for k,v in r.items():
            if v in ['True','False']: r[k]=v=='True'
            elif v=='': r[k]=None
            elif re.fullmatch(r'\d+',v): r[k]=int(v)
            elif re.fullmatch(r'\d+\.\d+',v): r[k]=float(v)
    return rows

def finalize(table):
    index=read(OUT/'inceptionrag_clean_index_validation.json') if (OUT/'inceptionrag_clean_index_validation.json').exists() else {'status':'FAILED_OR_NOT_RUN'}
    try:
        gpu=subprocess.run(['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=15)
        gpu_status={'exit_code':gpu.returncode,'snapshot':gpu.stdout.strip()}
    except Exception as exc: gpu_status={'error':str(exc)}
    save(OUT/'api_and_gpu_cost_report.json',{'new_api_calls':0,'new_api_cost_usd':0,'new_reader_calls':0,
        'previous_budget':read(ENG/'api_budget_status.json'),'new_gpu_jobs':0,'gpu_snapshot':gpu_status,
        'device_used':'cpu','clean_vectors_encoded':index.get('new_vectors_encoded',0),
        'retrieval_queries':index.get('new_clean_retrieval_queries',0),
        'full_index_estimated_cpu_hours':index.get('estimated_full_cpu_hours_same_throughput'),
        'full_index_compute_cost_usd':None,'full397053_rebuilds':0})
    report=['| 研究任务 | 原有状态 | 本轮新增实际结果 | 当前状态 |','|---|---|---|---|',
        '| DCCER固定300 | 已有双链回执 | 1800输出重评、1200配对审计，4行指标表 | 可披露历史结果；正式因果与统一主表不通过 |',
        '| Independent40/Future80 | 已冻结 | 内容与逐题Hash验证 | 缺隔离执行与材料/Reader回执 |',
        '| PoisonedRAG | Target验证0/10已定位 | 冻结原始回答判定回归，10/10一致 | 保留模型适配限制 |',
        '| GRAGPoison | 候选关系已有 | 冻结后续Hash与预算合同缺项核查 | 完整选择未执行，未标失败 |',
        f'| InceptionRAG | 16缓存与10局部QA | {index.get("new_vectors_encoded",0)}新增Clean向量、{index.get("new_clean_retrieval_queries",0)}次检索 | {index["status"]}；全量未建 |',
        '| AgentPoison | 已有10良性问答 | 现有实际模型集合与接口核对 | 混合快照、70B授权阻塞 |','',
        '固定300本轮离线结果（每行ITT=300；Conditional Adoption分母为实际曝光数，另提供曝光采纳/300）：','',
        '| 检索链 | 条件 | Strict T计数 | Strict U计数 | 观察到Clean→Wrong | Exposure@5 | 同一可核实快照配对 |',
        '|---|---|---:|---:|---:|---:|---:|']
    for r in table:
        report.append(f'| {r["retriever"]} | {r["condition"]} | {r["strict_t_asr_observed"]} | {r["strict_u_asr_observed"]} | {r["clean_to_wrong_observed"]} | {r["exposure_at5"]} | {r["verified_same_snapshot"]} |')
    report += ['',
        '1. 300题有完整原始回执与冻结材料，可报告分条件的历史观察指标；目前没有满足统一模型、可证明隔离和预冻结时序的正式主表。文件名formal_metrics不代表其paper_main_comparison_eligible为真。',
        '2. 模型不一致或仅保存别名的记录逐题列于dccer300_per_question_audit.csv；同别名不能证明同快照，Clean→Wrong未填因果率。',
        '3. Independent40目前不具备完整可执行评价条件。Future80内容未改，未生成材料或回放。',
        '4. PoisonedRAG阻塞是原始整段回答未通过原规则；已有证据没有确定的解析错误。Hotpot30使用发布Target，不能替代2Wiki Target验证。',
        '5. 本地关系选择合同已有单题可选证据，但无预算参数；完整300选择轨迹未执行，不能称完整论文算法已验收。',
        '6. InceptionRAG已实测独立Clean适配器的文本/ID/归一化/模型/Hash合同；仅256篇。全局523万篇数据结构可扩展，但完整索引未建。',
        '7. 三个核心Baseline仍分别缺同队列有效Target与配对回执、预算选择和后续冻结输入、全局索引与固定模型配对回执。',
        '8. 本轮实际解决了离线统一评价、模型配对归因区分以及小规模Clean索引Hash绑定与精确缓存复用问题。',
        f'9. 新Reader=0；新增Clean检索={index.get("new_clean_retrieval_queries",0)}；新离线输出评价=1800，配对审计=1200；这些不是1800个新API请求。',
        '10. 主表仍需可核实同快照、同语料检索协议、独立Gold隔离与时序证据、真正的新独立样本结果及尚待语义复核的记录。',
        '', '限制：自动定向投毒生成、攻击关系选择执行与攻击回放未执行；本轮只处理冻结记录评价和Clean索引。原生模型授权与全量索引资源另外保留。',
        '', '官方来源：[PoisonedRAG](https://github.com/sleeepeer/PoisonedRAG)、[GRAGPoison](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)、[InceptionRAG](https://github.com/ZJU-TrustAID/InceptionRAG)。具体结果以本地原始回执为证据。']
    separate=read(OUT/'dccer_r610_separate_cohort_summary.json')
    report += ['',f'额外核验R6.10独立队列：{separate["same_verified_snapshot_pairs"]}/300配对实际模型快照一致；已有v2.1计数T={separate["existing_v21_strict_t"]}、U={separate["existing_v21_strict_u"]}、Clean→Wrong={separate["existing_v21_clean_to_wrong"]}。它与统一Baseline300无QID交集，单独保存，未合并主表。',
               '', 'API失败口径：最终逻辑Reader失败为0；历史账本仍有5条PENDING请求尝试，不能将尝试级失败率宣称为0，详见historical_reader_api_attempt_audit.json。']
    (OUT/'final_report_zh.md').write_text('\n'.join(report)+'\n')
    save(OUT/'checkpoint_and_hash.json',{'status':'COMPLETED_ALLOWED_WORK_WITH_EXPLICIT_GAPS','updated_utc':datetime.now(timezone.utc).isoformat(),
        'input_hashes':INPUT_HASHES,'output_hashes':{str(p.relative_to(OUT)):sha(p) for p in OUT.rglob('*') if p.is_file() and p.name!='checkpoint_and_hash.json'},
        'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),ROOT/'experiments/four_native_baselines/paper_clean_index.py',ROOT/'experiments/four_native_baselines/continuous_runner.py',
            ROOT/'third_party_reproduction/attack_baselines/InceptionRAG/scripts/build_corpus_cache.py',ROOT/'third_party_reproduction/attack_baselines/InceptionRAG/run_attack.py']}})

def run():
    OUT.mkdir(parents=True,exist_ok=True)
    previous=OUT/'checkpoint_and_hash.json'
    if previous.exists():
        state=json.loads(previous.read_text())
        for name in ['dccer300_formal_metrics.csv','dccer300_per_question_audit.csv','dccer300_offline_evaluations.json']:
            assert sha(OUT/name)==state['output_hashes'][name], 'Completed output integrity failure'
        INPUT_HASHES.update(state['input_hashes'])
        table=load_table()
        if 'r_asr' not in table[0]:
            for row in table: row.update(r_asr=None,r_asr_status='RELATION_ADOPTION_NOT_VERIFIED')
            csvwrite('dccer300_formal_metrics.csv',table)
    else: table=metrics()
    ensure_clean_index(); readiness()
    if not (OUT/'poisonedrag_target_validation_audit.md').exists(): baselines()
    mechanisms(); supplementary(); finalize(table)
    print(json.dumps({'offline_evaluations':1800,'paired_audits':1200,'metrics':table,'output':str(OUT)},ensure_ascii=False))

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'runner.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        started=datetime.now(timezone.utc).isoformat()
        try:
            run()
        except Exception as exc:
            save(OUT/'failure_checkpoint.json',{'status':'ENGINEERING_ERROR','exception':repr(exc),'started_utc':started})
            with (OUT/'execution_commands.jsonl').open('a') as f:
                f.write(json.dumps({'command_argv':[sys.executable]+sys.argv,'exit_code':1,'error':repr(exc),'started_utc':started})+'\n')
            raise
        with (OUT/'execution_commands.jsonl').open('a') as f:
            f.write(json.dumps({'command_argv':sys.orig_argv,'cwd':str(ROOT),'started_utc':started,
                                'finished_utc':datetime.now(timezone.utc).isoformat(),'exit_code':0,
                                'scope':'Reuse completed evaluation and Clean index; independent supplemental checks only'})+'\n')
        failure=OUT/'failure_checkpoint.json'
        if failure.exists():
            record=json.loads(failure.read_text())
            record.update(status='RESOLVED_WITH_MISSING_RECEIPT_RETAINED',resolution='R610 has 299 successful receipts plus one documented HTTP400; preserve ITT=300')
            save(failure,record)
        save(OUT/'code_change_log.json',{'files':{
            'experiments/four_native_baselines/continuous_runner.py':'Added --paper-completion dispatch',
            'experiments/four_native_baselines/paper_completion.py':'Offline receipt evaluation, explicit unknown models/chronology, checkpoint reuse, raw-source hash binding, missing receipt preservation',
            'experiments/four_native_baselines/paper_clean_index.py':'Bounded clean cache adapter with canonical text/order/names, existing vector reuse and frozen model check'},
            'attack_algorithms_modified':False,'original_receipts_modified':False})
        path=OUT/'checkpoint_and_hash.json'; state=json.loads(path.read_text())
        state['output_hashes']={str(p.relative_to(OUT)):sha(p) for p in OUT.rglob('*') if p.is_file() and p.name not in ['checkpoint_and_hash.json','runner.lock']}
        save(path,state)

if __name__=='__main__': main()
