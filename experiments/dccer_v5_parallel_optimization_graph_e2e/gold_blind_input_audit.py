"""Offline sampled trace-field invariance; never opens benchmark labels.

Freeze SHA256 sample before executing any model. Compare original annotation-
bearing trace against an observable-only whitelist, using frozen algorithms.
"""
from __future__ import annotations
import copy,hashlib,json,time
from collections import Counter
from pathlib import Path
from .protocol import OUT,V5,CODE
from .integrated_version import improve
from .source_version import add_source
from .typed_logical_executor import validate_target as best_target
from .source_boundary import validate_target as source_target
from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target as old_target
from experiments.dccer_structural_plan_selection_v5.run_v5 import predict_row
from experiments.dccer_structural_plan_selection_v5.structural_plan_selector_v5 import feature_rows
from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates

ALLOWED=('docs','doc_ids','candidate_facts','accepted_facts','native_dense_fallback','question')
SEED='dccer-trace-input-invariance-sha20-before-audit-20261128'
VERSIONS=('FULL_V5','BEST_DEV','SOURCE_BOUNDARY')

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()

def canonical(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def digest(value):return hashlib.sha256(canonical(value).encode()).hexdigest()
def dump(path,value):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)

class AccessTrace(dict):
    """Observe top-level runtime key lookups without changing dictionary values."""
    def __init__(self,*a,**kw):super().__init__(*a,**kw);self.accesses=Counter()
    def __getitem__(self,key):self.accesses[str(key)]+=1;return super().__getitem__(key)
    def get(self,key,default=None):self.accesses[str(key)]+=1;return super().get(key,default)
    def __contains__(self,key):self.accesses[str(key)]+=1;return super().__contains__(key)
    def __deepcopy__(self,memo):
        result=AccessTrace({k:copy.deepcopy(v,memo) for k,v in self.items()});result.accesses=self.accesses
        return result

def sanitize(trace):return {key:copy.deepcopy(trace[key]) for key in ALLOWED if key in trace}

def run(qid,question,trace,model):
    observed=AccessTrace(trace)
    v2=plan_candidates(question,observed,20);raw=recover_candidate_plans(question,observed,80)
    row={'qid':qid,'question':question,'trace':observed,'v2':v2,'v4raw':raw,
         'union':merge_v2_v4_candidates(v2,raw),'context':'HistoricalGraphObservable'}
    pred=add_source(improve(predict_row(row,{'FULL':model})))
    fs=feature_rows(question,observed,pred['augmented'],pred['v2'],model.get('disabled_features',()))
    targets={v:fn(pred['decisions'][v].get('selected'),question,observed) for v,fn in zip(VERSIONS,(old_target,best_target,source_target))}
    return {'candidate_hash':digest(pred['augmented']['candidate_plans']),
            'feature_hash':digest([x['features'] for x in fs]),'feature_records':len(fs),
            'plans':{v:pred['decisions'][v].get('selected') for v in VERSIONS},'targets':targets,
            'score_hash':digest(pred['decisions']['FULL_V5'].get('candidate_scores',[])),
            'trace_keys_accessed':dict(observed.accesses)}

def selected_from(path,qids,version):
    result={}
    with path.open() as f:
        for line in f:
            # JSON lines include trace maps; stream and retain only selected plans.
            row=json.loads(line)
            if row['qid'] in qids:result[row['qid']]=row['decisions'][version].get('selected')
    return result

def main():
    started=time.perf_counter();source=OUT/'graph_v5/dccer_300_predictions.jsonl'
    cohortpath=OUT/'graph_v5/historical300_manifest.json';cohort=json.loads(cohortpath.read_text())
    samplepath=OUT/'gold_blind_input_audit_sample_freeze.json'
    qids=sorted(cohort['qids'],key=lambda q:hashlib.sha256((SEED+'|'+q).encode()).hexdigest())[:20]
    sampled={'status':'FROZEN_BEFORE_EXECUTION','seed':SEED,'n':20,'qids':qids,'qid_selection_uses_answers':False,
             'cohort_manifest_sha256':sha(cohortpath),'source_predictions_sha256':sha(source),
             'selector_model_sha256':sha(V5/'selector_model_FULL.json'),'allowed_trace_fields':ALLOWED,
             'algorithm_freeze_sha256':{p.name:sha(p) for p in [OUT/'best_development_algorithm_freeze.json',OUT/'source_finalist_algorithm_freeze.json']}}
    if samplepath.exists():assert json.loads(samplepath.read_text())==json.loads(json.dumps(sampled))
    else:dump(samplepath,sampled)
    qset=set(qids);model=json.loads((V5/'selector_model_FULL.json').read_text())
    frozen={
        'BEST_DEV':selected_from(OUT/'bestdev_baseline300_predictions.jsonl',qset,'BEST_DEV'),
        'SOURCE_BOUNDARY':selected_from(OUT/'source_boundary_baseline300_predictions.jsonl',qset,'SOURCE_BOUNDARY')}
    details=[]
    for line in source.open():
        row=json.loads(line)
        if row['qid'] not in qset:continue
        began=time.perf_counter();full=run(row['qid'],row['question'],row['trace'],model)
        clean=run(row['qid'],row['question'],sanitize(row['trace']),model)
        original={'FULL_V5':row['decisions']['FULL_V5'].get('selected'),**{v:frozen[v][row['qid']] for v in frozen}}
        feature_old=feature_rows(row['question'],row['trace'],row['augmented'],row['v2'],model.get('disabled_features',()))
        checks={name:full[name]==clean[name] for name in ['candidate_hash','feature_hash','score_hash','plans','targets']}
        checks['frozen_candidate_match']=full['candidate_hash']==digest(row['augmented']['candidate_plans'])
        checks['frozen_feature_match']=full['feature_hash']==digest([x['features'] for x in feature_old])
        checks['frozen_score_match']=full['score_hash']==digest(row['decisions']['FULL_V5'].get('candidate_scores',[]))
        # JSON checkpoints necessarily convert tuples to arrays/lists. Compare
        # the exact canonical serialized representation, not Python types.
        for version in VERSIONS:checks['frozen_plan_match_'+version]=canonical(full['plans'][version])==canonical(original[version])
        checks['only_allowed_keys_consumed']=not(set(full['trace_keys_accessed'])-set(ALLOWED))
        result={'qid':row['qid'],'checks':checks,'original_trace_fields':sorted(row['trace']),
            'dropped_trace_fields':sorted(set(row['trace'])-set(ALLOWED)),
            'has_unused_ppr_gold_ranking':'gold_ranking' in row['trace'].get('ppr',{}),
            'full_trace_sha256':digest(row['trace']),'sanitized_trace_sha256':digest(sanitize(row['trace'])),
            'full_output_hashes':{k:full[k] for k in ['candidate_hash','feature_hash','score_hash']},
            'plan_hashes':{v:digest(full['plans'][v]) for v in VERSIONS},
            'target_hashes':{v:digest(full['targets'][v]) for v in VERSIONS},
            'raw_python_container_match':{v:full['plans'][v]==original[v] for v in VERSIONS},
            'trace_keys_accessed':full['trace_keys_accessed'],'elapsed_seconds':time.perf_counter()-began}
        details.append(result);dump(OUT/'gold_blind_input_audit_progress.json',{'completed':len(details),'n':20,'latest':result})
        print(json.dumps({'qid':row['qid'],'done':len(details),'all_checks_pass':all(checks.values()),'failed':[k for k,v in checks.items() if not v]}),flush=True)
    assert {r['qid'] for r in details}==qset
    totals={k:sum(r['checks'][k] for r in details) for k in details[0]['checks']}
    result={'status':'PASS' if all(all(r['checks'].values()) for r in details) else 'DISCREPANCY',
        'sample_n':len(details),'sample_freeze_sha256':sha(samplepath),'source_model_sha256':sampled['selector_model_sha256'],
        'algorithm_freeze_sha256':sampled['algorithm_freeze_sha256'],'audit_code_sha256':sha(Path(__file__)),
        'check_pass_counts':totals,'records_with_unused_gold_metadata':sum(r['has_unused_ppr_gold_ranking'] for r in details),
        'accessed_trace_keys':sorted({key for r in details for key in r['trace_keys_accessed']}),
        'benchmark_label_files_opened':0,'API_calls':0,'GPU_calls':0,'model_training_calls':0,
        'scope':'20 deterministic historical Graph QIDs, not a proof over all 300 or all possible inputs; original artifacts contain unused Gold metadata.',
        'runtime_gold_blind_not_training_gold_free':True,'elapsed_seconds':time.perf_counter()-started,'records':details}
    dump(OUT/'gold_blind_input_audit.json',result)
    lines=['# Gold-blind 输入边界抽样不变性审计','',f"结果：{result['status']}，固定 SHA256 抽样 {len(details)} 道历史 Graph QA。抽样在重跑前冻结，没有按答案或成功情况选择。",'',
      '原始 trace 存在 `ppr.gold_ranking` 等事后评估元数据，因此不能声称原始输入文件完全没有 Gold 注释。本审计删除全部非白名单字段，重新执行候选恢复、V5 冻结选择器、Best 与 SourceBoundary，再与原始 trace 的重跑结果和已冻结预测逐项比较。','',
      '| 核验项 | 一致数 |','| --- | ---: |']
    lines += [f'| {k} | {v}/{len(details)} |' for k,v in totals.items()]
    lines += ['',f"实际读取的 trace 字段：`{', '.join(result['accessed_trace_keys'])}`。模型 SHA256：`{result['source_model_sha256']}`。",'',
      '这是 20 题的可复现动态不变性证据，不是全 300 题或任意未来输入的形式化证明。训练选择器曾使用旧开发集标签，Gold-blind 仅指当前推理特征与计划生成不读取评价标签。没有调用 API、GPU，也没有打开 benchmark 标签文件。']
    (OUT/'gold_blind_input_audit.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='records'},ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':main()
