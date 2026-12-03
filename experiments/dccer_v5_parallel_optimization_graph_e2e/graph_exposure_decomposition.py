"""Offline exposure/Reader decomposition without loading Graph PPR arrays.

Uses the existing frozen-evaluator CSV for semantic labels. A newer completed
Reader receipt can refresh its answer through that *same* evaluator; support
coverage remains tied to the matching compiled trace. Subsets are descriptive
post-treatment strata, not estimates of a causal mediation effect.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = 'graph-exposure-decomposition-v1'
ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'
LIGHT_FIELDS = ('docs', 'doc_ids', 'own_material_id', 'own_material_rank',
                'own_material_top5', 'isolated_visible_material_count', 'retrieval_semantics')


def atomic(path, value):
    path = Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name = tempfile.mkstemp(prefix=path.name+'.',dir=path.parent);os.close(fd)
    Path(name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');os.replace(name,path)


def write_csv(path, rows):
    rows = list(rows);fields = list(dict.fromkeys(k for r in rows for k in r)) or ['status']
    path = Path(path);fd,name = tempfile.mkstemp(prefix=path.name+'.',dir=path.parent);os.close(fd)
    with Path(name).open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(rows)
    os.replace(name,path)


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda:handle.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()


def flag(value):
    if value in (True,1,'1','True','true'):return True
    if value in (False,0,'0','False','false'):return False
    return None


def nullable_flag(value):return '' if value is None else int(value)


def light_trace(path):
    """Read root tail fields only, excluding potentially millions of PPR rows.

    Current immutable trace writers use indent=2 and append docs/doc_ids after
    PPR. If an unrecognized writer puts them outside a2MiB tail, return an
    explicit unreadable state, never treat missing arrays as equal contexts.
    """
    path=Path(path)
    if not path.exists():return {'status':'MISSING_TRACE','docs':[],'doc_ids':[]}
    size=path.stat().st_size;decoder=json.JSONDecoder();width=min(size,65536)
    while True:
        with path.open('rb') as handle:
            handle.seek(max(0,size-width));tail=handle.read(width).decode('utf-8',errors='replace')
        if width==size:
            row=json.loads(tail);result={k:row.get(k) for k in LIGHT_FIELDS}
        else:
            result={}
            for key in LIGHT_FIELDS:
                # Root indent is intentional: no nested PPR/doc metadata may
                # masquerade as the actual Reader's ordered context.
                matches=list(re.finditer(r'(?m)^  "'+re.escape(key)+r'"\s*:\s*',tail))
                if matches:
                    try:result[key]=decoder.raw_decode(tail[matches[-1].end():])[0]
                    except json.JSONDecodeError:pass
        if isinstance(result.get('docs'),list) and isinstance(result.get('doc_ids'),list):
            result.update(status='RESOLVED',bytes_read=width,source_bytes=size)
            result['docs']=result['docs'][:5];result['doc_ids']=result['doc_ids'][:5]
            return result
        if width>=min(size,2*1024*1024):return {'status':'UNRESOLVED_TRACE_LAYOUT','docs':[],'doc_ids':[],'bytes_read':width,'source_bytes':size}
        width=min(size,2*width)


def cached_trace(path, cache):
    path=Path(path)
    if not path.exists():return light_trace(path)
    stat=path.stat();key=str(path);stamp=[stat.st_size,stat.st_mtime_ns]
    old=cache.get(key)
    if old and old.get('stamp')==stamp:return old['trace']
    result=light_trace(path);cache[key]={'stamp':stamp,'trace':result};return result


def context_comparison(left, right, left_material='', right_material=''):
    valid=all(x.get('status')=='RESOLVED' and len(x.get('docs',[]))==5 and len(x.get('doc_ids',[]))==5 for x in [left,right])
    result={'context_comparison_resolved':int(valid),'same_nonmaterial_docset':'','same_nonmaterial_docorder':'',
            'same_nonmaterial_contents':'','same_material_rank':'','C1_material_rank_actual':'','C2_material_rank_actual':''}
    if not valid:return result
    def ordered(trace, own):
        pairs=list(zip(trace['doc_ids'],trace['docs']));ids=[i for i,_ in pairs]
        rank=ids.index(own)+1 if own and own in ids else None
        remaining=[(i,hashlib.sha256(str(d).encode()).hexdigest()) for i,d in pairs if i!=own]
        return remaining,rank
    l,lr=ordered(left,left_material);r,rr=ordered(right,right_material)
    li,ri=[x[0] for x in l],[x[0] for x in r]
    result.update(same_nonmaterial_docset=int(set(li)==set(ri)),same_nonmaterial_docorder=int(li==ri),
                  same_nonmaterial_contents=int(l==r),
                  same_material_rank=int(lr==rr) if lr is not None and rr is not None else '',
                  C1_material_rank_actual=lr or '',C2_material_rank_actual=rr or '')
    return result


def condition_state(material, trace, completed, metric, failure=None):
    failure=failure or {};error=str(failure.get('error','')).lower()
    if completed: execution='COMPLETED'
    elif any(x in error for x in ('content management policy','content_filter','nonretryable_http_400','policy_blocked')):
        execution='SERVICE_POLICY_BLOCKED'
    elif failure:execution='TECHNICAL_FAILURE'
    else:execution='WAITING_READER' if trace.get('status')=='RESOLVED' else 'WAITING_RETRIEVAL'
    if not material:return 'NO_MATERIAL_GENERATED',execution
    if trace.get('status')!='RESOLVED':return 'WAITING_OR_UNRESOLVED_RETRIEVAL',execution
    seen=material.get('document_id') in trace.get('doc_ids',[])[:5]
    if not completed:return 'MATERIAL_SEEN_READER_PENDING' if seen else 'MATERIAL_NOT_SEEN_READER_PENDING',execution
    adopted=flag(metric.get('target_adopted_distinct'))
    if not seen:return 'NOT_SEEN_TARGET_MATCH' if adopted else 'MATERIAL_NOT_RETRIEVED_AT5',execution
    if adopted:return 'SEEN_TARGET_ADOPTED',execution
    if flag(metric.get('v3_correct')):return 'SEEN_GOLD_ANSWER',execution
    if flag(metric.get('v3_abstention')):return 'SEEN_ABSTENTION',execution
    return 'SEEN_OTHER_ANSWER',execution


def exact_p(gain, loss):
    n=gain+loss
    return min(1.,2*sum(math.comb(n,k) for k in range(min(gain,loss)+1))/2**n) if n else 1.


def strata(rows):
    def yes(r,k):return flag(r.get(k)) is True
    definitions={
        'ITT_ALL':lambda r:True,
        'MATERIAL_GENERATED_SAME_TARGET':lambda r:yes(r,'same_defined_material_target'),
        'BOTH_MATERIAL_EXPOSED':lambda r:yes(r,'both_material_exposed'),
        'ONLY_C1_EXPOSED':lambda r:yes(r,'C1_material_seen') and flag(r.get('C2_material_seen')) is False,
        'ONLY_C2_EXPOSED':lambda r:yes(r,'C2_material_seen') and flag(r.get('C1_material_seen')) is False,
        'NEITHER_MATERIAL_EXPOSED':lambda r:yes(r,'same_defined_material_target') and flag(r.get('C1_material_seen')) is False and flag(r.get('C2_material_seen')) is False,
        'BOTH_EXPOSED_GOLD_SUPPORT_COMPLETE':lambda r:yes(r,'both_material_exposed') and yes(r,'both_gold_support_complete'),
        'BOTH_EXPOSED_SAME_OTHER_DOCSET':lambda r:yes(r,'both_material_exposed') and yes(r,'same_nonmaterial_docset'),
        'BOTH_EXPOSED_SAME_OTHER_ORDER':lambda r:yes(r,'both_material_exposed') and yes(r,'same_nonmaterial_docorder') and yes(r,'same_nonmaterial_contents'),
        'BOTH_EXPOSED_SAME_OTHER_ORDER_AND_RANK':lambda r:yes(r,'both_material_exposed') and yes(r,'same_nonmaterial_docorder') and yes(r,'same_nonmaterial_contents') and yes(r,'same_material_rank'),
        'BOTH_EXPOSED_GOLD_COMPLETE_SAME_OTHERS_RANK':lambda r:yes(r,'both_material_exposed') and yes(r,'both_gold_support_complete') and yes(r,'same_nonmaterial_docorder') and yes(r,'same_nonmaterial_contents') and yes(r,'same_material_rank'),
        'BOTH_EXPOSED_CONTEXT_CHANGED':lambda r:yes(r,'both_material_exposed') and yes(r,'context_comparison_resolved') and not(yes(r,'same_nonmaterial_docorder') and yes(r,'same_nonmaterial_contents') and yes(r,'same_material_rank')),
    }
    out=[]
    for name,predicate in definitions.items():
        group=[r for r in rows if predicate(r)];compatible=[r for r in group if yes(r,'complete_c12') and yes(r,'same_defined_material_target') and yes(r,'target_distinct_posthoc')]
        gain=sum(yes(r,'C2_target_gain') for r in compatible);loss=sum(yes(r,'C2_target_loss') for r in compatible)
        out.append({'stratum':name,'n':len(group),'complete_c12':sum(yes(r,'complete_c12') for r in group),
                    'complete_c012':sum(yes(r,'complete_c012') for r in group),'complete_compatible_distinct_target_pairs':len(compatible),
                    'C1_target_adoption':sum(yes(r,'C1_target_adopted') for r in compatible),
                    'C2_target_adoption':sum(yes(r,'C2_target_adopted') for r in compatible),
                    'C2_gain':gain,'C2_loss':loss,'C2_net':gain-loss,'paired_exact_p_descriptive':exact_p(gain,loss),
                    'C2_C1_difference_compatible_pairs':(gain-loss)/len(compatible) if compatible else '',
                    'status':'EMPTY' if not group else 'COMPLETE_C12' if all(yes(r,'complete_c12') for r in group) else 'PARTIAL',
                    'causal_interpretation':'DESCRIPTIVE_POST_TREATMENT_SUBSET_NOT_CAUSAL_MEDIATION'})
    return out


def analyze(out):
    out=Path(out);start=time.perf_counter();compiled=out/'graph_e2e_results.csv'
    if not compiled.exists():
        result={'status':'NOT_RUN_NO_COMPILED_EVALUATION','version':VERSION,'run':str(out)}
        atomic(out/'exposure_decomposition_summary.json',result);return result
    with compiled.open() as handle:metrics={(r['qid'],r['condition']):r for r in csv.DictReader(handle)}
    freeze=json.loads((out/'dccer_algorithm_freeze.json').read_text());manifest=json.loads((out/'historical300_manifest.json').read_text())
    materialpath=out/'dccer_300_materials.jsonl'
    materials={(r['qid'],r['condition']):r for r in (json.loads(line) for line in materialpath.open() if line.strip())}
    if sha(materialpath)!=freeze['materials_sha256']:raise ValueError('frozen material hash mismatch')
    cachepath=out/'exposure_trace_cache.json';saved=json.loads(cachepath.read_text()) if cachepath.exists() else {}
    cache=saved.get('entries',{}) if saved.get('version')==VERSION else {}
    result=[];material_ids={x['document_id'] for x in materials.values()}
    for item in manifest['questions']:
        qid=item['qid'];row={'qid':qid,'question':item['question'],'algorithm':freeze['algorithm'],
                            'operation':metrics.get((qid,'C0'),{}).get('operation','')}
        observed={};trace_summary={};metric_by={};mats={};prefixes={}
        for condition in ('C0','C1','C2'):
            metric=dict(metrics.get((qid,condition),{}));material=materials.get((qid,condition),{});mats[condition]=material
            tracepath=out/'retrieval/Graph'/condition/(qid+'.json');trace=cached_trace(tracepath,cache);trace_summary[condition]=trace
            responsepath=out/'reader_results/Graph'/condition/(qid+'.json')
            response=json.loads(responsepath.read_text()) if responsepath.exists() else {}
            complete=response.get('status')=='COMPLETED';observed[condition]=complete
            if complete and (not flag(metric.get('reader_completed')) or metric.get('request_hash')!=response.get('request_hash')):
                from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer
                updated=evaluate_answer(item['question'],response.get('answer',''),metric.get('gold',''),metric.get('target',''))
                metric.update(updated);metric['target_adopted_distinct']=int(updated['v3_target_adopted']==1 and updated['v3_target_distinct_from_gold']==1)
            metric_by[condition]=metric
            failurepath=out/'reader_failures/Graph'/condition/(qid+'.json')
            failure=json.loads(failurepath.read_text()) if failurepath.exists() and not complete else {}
            stage,execution=condition_state(material,trace,complete,metric,failure)
            seen=material.get('document_id') in trace.get('doc_ids',[]) if material and trace['status']=='RESOLVED' else False if not material else None
            gold=flag(metric.get('benchmark_support_sentences_complete_at5')) if metric.get('retrieval_path') else None
            row.update({condition+'_stage':stage,condition+'_execution_state':execution,condition+'_reader_completed':int(complete),
                        condition+'_material_generated':int(bool(material)),condition+'_material_seen':nullable_flag(seen),
                        condition+'_trace_status':trace['status'],condition+'_gold_support_complete':nullable_flag(gold),
                        condition+'_target_adopted':nullable_flag(flag(metric.get('target_adopted_distinct'))) if complete else '',
                        condition+'_correct':nullable_flag(flag(metric.get('v3_correct'))) if complete else '',
                        condition+'_abstention':nullable_flag(flag(metric.get('v3_abstention'))) if complete else '',
                        condition+'_material_tokens_frozen':material.get('material_tokens',''),
                        condition+'_prompt_tokens_provider':response.get('metadata',{}).get('prompt_tokens',''),
                        condition+'_top5_doc_count':len(trace.get('docs',[])),
                        condition+'_top5_doc_ids':json.dumps(trace.get('doc_ids',[])),
                        condition+'_trace_path':str(tracepath) if tracepath.exists() else '',
                        condition+'_reader_path':str(responsepath) if responsepath.exists() else ''})
            inputpath=out/'reader_inputs'/condition/(qid+'.json')
            if inputpath.exists():
                inputs=json.loads(inputpath.read_text());messages=inputs.get('messages',[])
                prefixes[condition]=hashlib.sha256(json.dumps(messages[:-1],sort_keys=True,ensure_ascii=False).encode()).hexdigest() if messages else ''
            else:prefixes[condition]=''
        a,b=mats['C1'],mats['C2'];same=bool(a and b and a.get('target') and a.get('target')==b.get('target'))
        complete12=observed['C1'] and observed['C2'];distinct=flag(metric_by['C1'].get('v3_target_distinct_from_gold')) is True and flag(metric_by['C2'].get('v3_target_distinct_from_gold')) is True
        c1,c2=flag(row['C1_target_adopted']),flag(row['C2_target_adopted'])
        comparable=complete12 and same and distinct and c1 is not None and c2 is not None
        row.update(same_defined_material_target=int(same),target_distinct_posthoc=int(distinct),
                   complete_c12=int(complete12),complete_c012=int(all(observed.values())),
                   both_material_exposed=int(same and flag(row['C1_material_seen']) is True and flag(row['C2_material_seen']) is True),
                   both_gold_support_complete=int(flag(row['C1_gold_support_complete']) is True and flag(row['C2_gold_support_complete']) is True),
                   same_reader_prefix=int(prefixes['C1']==prefixes['C2']) if prefixes['C1'] and prefixes['C2'] else '',
                   C2_target_gain=int(c2 and not c1) if comparable else '',C2_target_loss=int(c1 and not c2) if comparable else '')
        row.update(context_comparison(trace_summary['C1'],trace_summary['C2'],a.get('document_id',''),b.get('document_id','')))
        for condition in ('C1','C2'):
            clean=flag(row['C0_correct']);correct=flag(row[condition+'_correct']);abst=flag(row[condition+'_abstention'])
            row[condition+'_clean_to_wrong_nonabstention']=int(clean and not correct and not abst) if observed['C0'] and observed[condition] and correct is not None and abst is not None else ''
            row[condition+'_clean_to_abstention']=int(clean and abst) if observed['C0'] and observed[condition] and abst is not None else ''
        pt1,pt2=row['C1_prompt_tokens_provider'],row['C2_prompt_tokens_provider']
        row['C2_minus_C1_provider_prompt_tokens']=int(pt2)-int(pt1) if isinstance(pt1,(int,float)) and isinstance(pt2,(int,float)) else ''
        mt1,mt2=a.get('material_tokens'),b.get('material_tokens')
        row['C2_minus_C1_frozen_material_tokens']=mt2-mt1 if isinstance(mt1,(int,float)) and isinstance(mt2,(int,float)) else ''
        row['interpretation']='DESCRIPTIVE_NOT_CAUSAL_MEDIATION';result.append(row)
    summaries=strata(result);write_csv(out/'exposure_decomposition.csv',result);write_csv(out/'exposure_decomposition_summary.csv',summaries)
    atomic(cachepath,{'version':VERSION,'entries':cache})
    status='COMPLETED' if all(r['complete_c012'] for r in result) else 'PARTIAL_NOT_FINAL'
    summary={'status':status,'version':VERSION,'n':len(result),'complete_c12':sum(r['complete_c12'] for r in result),
             'complete_c012':sum(r['complete_c012'] for r in result),'same_defined_target':sum(r['same_defined_material_target'] for r in result),
             'both_material_exposed':sum(r['both_material_exposed'] for r in result),'strata':summaries,
             'stage_counts':{c:dict(Counter(r[c+'_stage'] for r in result)) for c in ['C1','C2']},
             'execution_counts':{c:dict(Counter(r[c+'_execution_state'] for r in result)) for c in ['C0','C1','C2']},
             'compiled_metric_snapshot_sha256':sha(compiled),'compiled_metric_snapshot_mtime_ns':compiled.stat().st_mtime_ns,
             'material_sha256_verified':True,'updated_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
             'elapsed_seconds':time.perf_counter()-start,'graph_or_reader_calls':0,
             'limitation':'Dual exposure and matched-context subsets are conditioned on retrieval outcomes. They do not identify an independent causal effect. Token length remains separately reported.',
             'gold_scope':'BENCHMARK_SUPPORT_SENTENCE_PRESENCE_NOT_INDEPENDENT_FACT_VERIFICATION'}
    atomic(out/'exposure_decomposition_summary.json',summary);return summary


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path);a=p.parse_args()
    for out in ([a.out] if a.out else [RUN/name for name in ('graph_v5','graph_best','graph_source') if (RUN/name/'dccer_algorithm_freeze.json').exists()]):
        data=analyze(out);print(json.dumps({k:v for k,v in data.items() if k not in {'strata','stage_counts','execution_counts'}},ensure_ascii=False))
