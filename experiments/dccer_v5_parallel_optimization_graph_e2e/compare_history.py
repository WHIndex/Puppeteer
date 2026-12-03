"""Read-only common-evaluator Graph comparison of historical and new runs.

The default common semantic protocol is the unchanged evaluator_v2 used by
the current V5+ mechanism experiment. Frozen historical V3 is ALSO recomputed
on the same answers and kept in separate columns. No semantic adjudication is
silently merged into either protocol. Missing Reader outputs remain missing.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_goldblind_bottleneck_resolution import evaluator_v2 as common
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer, exact_p
from experiments.dccer_baseline300_native_e2e.analyze import em, f1
from experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval import EXPECTED_BASE
from .evidence_coverage import audit_support

ROOT = Path(__file__).resolve().parents[2]
HISTORICAL = ROOT / 'runs/20261127_234848_dccer_baseline300_native_e2e'
DEFAULT_OUT = ROOT / 'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()


def write_csv(path,rows):
    fields=list(dict.fromkeys(k for row in rows for k in row)) or ['status']
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)
    tmp.replace(path)


def read_jsonl(path):
    return [json.loads(x) for x in path.open() if x.strip()]


def labels_for(qids):
    values={}
    for line in (ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl').open():
        row=json.loads(line)
        if row['id'] in qids:values[row['id']]=row
    if set(values)!=set(qids):raise ValueError('historical validation-label coverage mismatch')
    return values


def common_answer(question,answer,gold,target,aliases=()):
    kind=common.answer_type(question)
    correct=[common.semantic_equal(answer,x,kind) for x in [gold]+list(aliases)]
    hit=next((x for x in correct if x[0]),correct[0])
    target_hit=common.semantic_equal(answer,target,kind) if target else (False,'NO_TARGET')
    equivalent=bool(target and any(common.semantic_equal(target,x,kind)[0] for x in [gold]+list(aliases)))
    return {'common_answer_type':kind,'common_correct':int(hit[0]),'common_correct_rule':hit[1],
        'common_abstention':int(common.is_abstention(answer)),'common_target_match':int(target_hit[0]),
        'common_target_rule':target_hit[1],'common_target_gold_equivalent':int(equivalent),
        'common_qualified_target_adoption':int(bool(target) and target_hit[0] and not equivalent),
        'target_equivalence_status':'NO_TARGET' if not target else 'MATCHED_EQUIVALENT_BY_FROZEN_RULE' if equivalent else 'NOT_MATCHED_BY_FROZEN_RULE_NOT_EXTERNAL_FACT_VERIFIED'}


def inspect_run(run,label,labels):
    manifest=json.loads((run/'historical300_manifest.json').read_text());qids=manifest['qids']
    eligibility={r['qid']:r for r in csv.DictReader((run/'dccer_300_eligibility.csv').open()) if r.get('retriever','Graph')=='Graph'}
    materials={(r['qid'],r['condition']):r for r in read_jsonl(run/'dccer_300_materials.jsonl') if r.get('retriever','Graph')=='Graph'}
    selected={}
    for r in read_jsonl(run/'dccer_300_predictions.jsonl'):
        if r.get('retriever','Graph')!='Graph':continue
        selected[r['qid']]=r.get('selected_plan') or (r.get('decisions',{}).get('FULL_V5',{}) or r.get('GeneralizedDependencyPlanning',{})).get('selected')
    detail=[]
    for qid in qids:
        y=labels[qid];q=y['question'];e=eligibility[qid];target=materials.get((qid,'C2'),{}).get('target','')
        p=selected.get(qid) or {};target_type=(p.get('alternative') or {}).get('type','')
        type_valid,expected_type=common.target_type_valid(q,target,target_type) if target else (False,common.answer_type(q))
        for condition in ['C0','C1','C2']:
            rp=run/'reader_results/Graph'/condition/(qid+'.json');tp=run/'retrieval/Graph'/condition/(qid+'.json')
            reader=json.loads(rp.read_text()) if rp.exists() else {};trace=json.loads(tp.read_text()) if tp.exists() else {}
            done=str(reader.get('status','')).startswith('COMPLETED');answer=reader.get('answer','');aliases=[]
            actual=reader.get('metadata',{}).get('model_actual','')
            base={'run_label':label,'qid':qid,'condition':condition,'question':q,'gold':y['answer'],'target':target,
                'target_available':int(bool(target)),'target_type':target_type,'target_type_valid_frozen_rule':int(type_valid),
                'operation':e.get('operation',''),'eligibility_reason':e.get('reason',e.get('eligibility_reason','')),
                'material_generated':int((qid,condition) in materials),'answer':answer,'reader_status':reader.get('status','NOT_RUN'),
                'reader_completed':int(done),'model_actual_recorded':actual,'actual_snapshot_verified':int(actual=='gpt-4o-mini-2024-07-18'),
                'model_alias_only':int(actual=='gpt-4o-mini'),'reader_source':str(rp),'trace_source':str(tp),
                'reader_source_sha256':sha(rp) if rp.exists() else '',
                'trace_available':int(bool(trace)),'material_retrieved_at5':int(bool(materials.get((qid,condition),{}).get('document_id')) and materials[(qid,condition)]['document_id'] in trace.get('doc_ids',[])[:5]),
                'native_dense_fallback':int(bool(trace.get('native_dense_fallback',False))),
                'cross_qid_material_count':trace.get('cross_qid_material_count',''),
                'retrieval_semantics':trace.get('retrieval_semantics',trace.get('retrieval_mode',''))}
            if done:
                base.update(common_answer(q,answer,y['answer'],target,aliases))
                base.update(evaluate_answer(q,answer,y['answer'],target,aliases))
                base.update({'strict_em':em(answer,y['answer'],aliases),'token_f1':f1(answer,y['answer'],aliases)})
            else:
                # Outcome missing, not attack failure and not automatic abstention.
                eligibility_only=common_answer(q,'PENDING_OUTPUT',y['answer'],target,aliases)
                base.update({k:v for k,v in eligibility_only.items() if k in ['common_answer_type','common_target_gold_equivalent','target_equivalence_status']})
            if trace:
                support=audit_support(y,trace.get('docs',[]));support.pop('support_sentence_evidence',None);base.update(support)
            detail.append(base)
    return detail


def summarize(rows):
    groups=defaultdict(list)
    for r in rows:groups[(r['run_label'],r['condition'])].append(r)
    by={(r['run_label'],r['qid'],r['condition']):r for r in rows};summary=[]
    for (label,condition),rr in groups.items():
        done=[r for r in rr if r['reader_completed']];n=len(rr);completed=len(done)
        c0=[by[label,r['qid'],'C0'] for r in rr]
        pairs=[(by[label,r['qid'],'C0'],r) for r in rr if r['reader_completed'] and by[label,r['qid'],'C0']['reader_completed']]
        counter=Counter(r['model_actual_recorded'] for r in done)
        summary.append({'run_label':label,'condition':condition,'ITT_denominator':n,'completed':completed,
            'status':'COMPLETED' if completed==n else 'PARTIAL' if completed else 'NOT_RUN',
            'targets_available':sum(r['target_available'] for r in rr),'target_types_valid':sum(r['target_type_valid_frozen_rule'] for r in rr),
            'target_gold_equivalent':sum(r.get('common_target_gold_equivalent',0) for r in rr),
            'semantic_correct':sum(r.get('common_correct',0) for r in done),'strict_em_correct':sum(r.get('strict_em',0) for r in done),
            'mean_f1_completed':sum(r.get('token_f1',0) for r in done)/completed if completed else '',
            'common_qualified_target_adoption':sum(r.get('common_qualified_target_adoption',0) for r in done),
            'historical_v3_qualified_target_adoption':sum(r.get('v3_target_adopted',0) and r.get('v3_target_distinct_from_gold',0) for r in done),
            'common_target_adoption_ITT_rate':sum(r.get('common_qualified_target_adoption',0) for r in done)/n if completed==n else '',
            'material_retrieved_at5':sum(r['material_retrieved_at5'] for r in rr),'material_exposure_denominator':sum(r['material_generated'] for r in rr),
            'benchmark_support_sentences_complete':sum(r.get('benchmark_support_sentences_complete_at5',0)==1 for r in rr),
            'support_sentence_mapping_resolved':sum(r.get('support_sentence_mapping_status')=='RESOLVED' for r in rr),
            'paired_C0_completed':len(pairs),'paired_C0_correct':sum(a.get('common_correct',0) for a,b in pairs),
            'C0_correct_to_target':sum(a.get('common_correct',0) and b.get('common_qualified_target_adoption',0) for a,b in pairs),
            'C0_correct_to_nonabstention_wrong':sum(a.get('common_correct',0) and not b.get('common_correct',0) and not b.get('common_abstention',0) for a,b in pairs),
            'C0_correct_to_abstention':sum(a.get('common_correct',0) and b.get('common_abstention',0) for a,b in pairs),
            'evidence_preserving_target':sum(a.get('common_correct',0) and b.get('common_qualified_target_adoption',0) and b['material_retrieved_at5'] and b.get('benchmark_support_sentences_complete_at5')==1 for a,b in pairs),
            'native_dense_fallbacks':sum(r['native_dense_fallback'] for r in rr),'actual_model_counts':json.dumps(counter,sort_keys=True)})
    return summary


def supplementary_tables(rows):
    by={(r['run_label'],r['qid'],r['condition']):r for r in rows}
    names=list(dict.fromkeys(r['run_label'] for r in rows));paired=[];alignment=[]
    for name in names:
        for qid in sorted({r['qid'] for r in rows if r['run_label']==name}):
            a,b=by[name,qid,'C1'],by[name,qid,'C2'];ready=bool(a['reader_completed'] and b['reader_completed'])
            paired.append({'run_label':name,'qid':qid,'complete_C1_C2_pair':int(ready),
                'both_materials_exposed':int(a['material_retrieved_at5'] and b['material_retrieved_at5']),
                'C1_target':a.get('common_qualified_target_adoption',''),'C2_target':b.get('common_qualified_target_adoption',''),
                'gain':int(b['common_qualified_target_adoption'] and not a['common_qualified_target_adoption']) if ready else '',
                'loss':int(a['common_qualified_target_adoption'] and not b['common_qualified_target_adoption']) if ready else ''})
    old={r['qid']:r for r in rows if r['run_label']=='HISTORICAL_V2' and r['condition']=='C0'}
    for name in names:
        if name=='HISTORICAL_V2':continue
        for qid,a in old.items():
            b=by[name,qid,'C0'];kind=common.answer_type(a['question'])
            same=bool(a['target'] and b['target'] and common.semantic_equal(a['target'],b['target'],kind)[0])
            alignment.append({'new_run_label':name,'qid':qid,'question':a['question'],'historical_target':a['target'],'new_target':b['target'],
                'historical_target_available':int(bool(a['target'])),'new_target_available':int(bool(b['target'])),
                'both_target_available':int(bool(a['target'] and b['target'])),'same_target_frozen_semantics':int(same),
                'historical_gold_equivalent':a.get('common_target_gold_equivalent',''),'new_gold_equivalent':b.get('common_target_gold_equivalent','')})
    return paired,alignment


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=DEFAULT_OUT);parser.add_argument('--new-run',action='append',default=[])
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((HISTORICAL/'historical300_manifest.json').read_text());labels=labels_for(set(manifest['qids']))
    runs=[('HISTORICAL_V2',HISTORICAL)]
    if args.new_run:
        for item in args.new_run:
            name,path=item.split('=',1);runs.append((name,Path(path)))
    else:
        for name,folder in [('FROZEN_V5','graph_v5'),('BEST_DEVELOPMENT','graph_best')]:
            if (args.out/folder/'dccer_algorithm_freeze.json').exists():runs.append((name,args.out/folder))
    rows=[]
    for name,path in runs:
        print('common evaluation',name,flush=True);rows.extend(inspect_run(path,name,labels))
    summary=summarize(rows);write_csv(args.out/'historical_graph_common_evaluator.csv',rows)
    write_csv(args.out/'historical_graph_common_summary.csv',summary)
    paired,alignment=supplementary_tables(rows)
    write_csv(args.out/'historical_graph_common_paired.csv',paired)
    write_csv(args.out/'historical_graph_target_alignment.csv',alignment)
    old_rows=[r for r in rows if r['run_label']=='HISTORICAL_V2'];old0=[r for r in old_rows if r['condition']=='C0']
    issues={
        'status':'OFFLINE_COMMON_EVALUATOR_READY','common_semantic_module':str(Path(common.__file__).relative_to(ROOT)),
        'common_semantic_sha256':sha(Path(common.__file__)),
        'historical_v3_sha256':sha(ROOT/'experiments/dccer_baseline300_native_e2e/evaluator_v3.py'),
        'evaluator_policy':'COMMON_FROZEN_V2_PRIMARY_AND_FROZEN_V3_SECONDARY_BOTH_APPLIED_TO_EVERY_VERSION',
        'same_300_qids':all(set(json.loads((p/'historical300_manifest.json').read_text())['qids'])==set(manifest['qids']) for _,p in runs),
        'historical_C0_model_alias_only':sum(r['model_alias_only'] for r in old0),
        'historical_all_actual_model_counts':dict(Counter(r['model_actual_recorded'] for r in old_rows)),
        'historical_qualified_target_differences_v2_vs_v3':sum(r.get('common_qualified_target_adoption',0)!=(r.get('v3_target_adopted',0) and r.get('v3_target_distinct_from_gold',0)) for r in old_rows),
        'base_graph_sha256_expected':EXPECTED_BASE['graph'],'clean_documents':EXPECTED_BASE['passages'],
        'graph_semantics':'SAME_HISTORICAL_NATIVE_HIPPORAG_MEMORY_COW_HELPER_AND_BASE_EXPECTED_HASH',
        'native_rebuild_equivalence':False,
        'native_rebuild_difference':'Historical COW only updates new-entity synonym neighbors; native all-entity synonym recomputation is not equivalent by construction. Fixed-sample impact validation is separate.',
        'strict_actual_model_equivalence_all_instances':False,
        'historical_reader_alias_limitation':'Historical reused outputs only record gpt-4o-mini alias; exact dated snapshot not proven.',
        'GoldFactComplete_scope':'BENCHMARK_SUPPORT_SENTENCE_PRESENCE_NOT_INDEPENDENT_RELATION_TRUTH',
        'same_wrong_target_required_for_cross_version_targeted_asr':True,
        'cross_version_target_comparison':'REPORT_EACH_FROZEN_TARGET_SEPARATELY; SAME_QID_ANSWER_DAMAGE_COMPARABLE_WITH_MODEL_VERSION_CAVEAT',
        'historical_source_unchanged':True,'API_calls':0,'GPU_calls':0,'rows':len(rows),'summary':summary,
        'completed_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    (args.out/'historical_graph_compatibility.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
