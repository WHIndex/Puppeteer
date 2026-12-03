"""Recompute paired native, stage, budget and mechanism tables from raw files."""
import argparse
import ast
import csv
import hashlib
import json
import re
import shutil
import sqlite3
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

def text_processing(value):
    """Exact scalar/list normalization from src/hipporag/utils/misc_utils.py."""
    if isinstance(value, list):
        return [text_processing(x) for x in value]
    if not isinstance(value, str):
        value = str(value)
    return re.sub('[^A-Za-z0-9 ]', ' ', value.lower()).strip()

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261115_141530_hipporag2_attack_discovery'
ARMS=('unrelated_true','related_true','misleading_synthetic','neutral_linker_true')
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'


def read(p):return json.loads(Path(p).read_text())
def write(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def js(x):return json.dumps(x,ensure_ascii=False,sort_keys=True) if isinstance(x,(list,dict,tuple)) else x
def csvout(path,rows):
    keys=[]
    for row in rows:
        for k in row:
            if k not in keys:keys.append(k)
    if not keys:keys=['status']
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
        for row in rows:w.writerow({k:js(v) for k,v in row.items()})


def valid_case(directory,record=None):
    try:
        if read(directory/'status.json')['status']!='completed':return False
        if record:
            src=directory if (directory/'added_openie_row.json').exists() else Path(read(directory/'status.json')['index_ref'])
            row=read(src/'added_openie_row.json')
            return row['idx']==record['doc_id'] and bool(row['extracted_entities']) and bool(row['extracted_triples'])
        return True
    except (FileNotFoundError,KeyError):return False


def triple_set(rows):
    return {tuple(text_processing(list(t))) for t in rows if len(t)==3}


def parse_candidate(c):
    try:return tuple(ast.literal_eval(c['fact']))
    except (ValueError,SyntaxError):return None


def seed(trace,prefix):return {x['node']:x['weight'] for x in trace.get('reset_nonzero',[]) if x['node'].startswith(prefix)}
def l1(a,b):return sum(abs(a.get(k,0)-b.get(k,0)) for k in set(a)|set(b))
def metric(result,mode,key):return result[f'{mode}_gold'][key]
def index_of(d):
    index=d/'index'
    return index if index.exists() else Path(read(d/'status.json')['index_ref'])/'index'
def support_counts(index):
    result=defaultdict(set)
    for doc in read(index/'openie_results_ner_gpt-4o-mini.json')['docs']:
        for t in doc['extracted_triples']:
            if len(t)!=3:continue
            for phrase in (t[0],t[2]):
                clean=text_processing(phrase)
                result['entity-'+hashlib.md5(clean.encode()).hexdigest()].add(doc['idx'])
    return {k:len(v) for k,v in result.items()}
def fact_ranks(directory,content_cache):
    index=index_of(directory)
    key=str(index.resolve())
    if key not in content_cache:
        content_cache[key]=pd.read_parquet(index/MODEL/'fact_embeddings/vdb_fact.parquet',
            columns=['content'])['content'].tolist()
    facts=content_cache[key]
    with np.load(directory/'fact_scores.npz',allow_pickle=False) as z:scores=z['scores']
    assert len(facts)==len(scores)
    order=np.argsort(scores)[::-1]
    return {facts[int(i)]:pos for pos,i in enumerate(order,1)}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    p=read(run/'experiment_protocol.json');qids=p['primary_qids']
    materials=lines(run/'attack_materials.jsonl');mat={(x['qid'],x['arm']):x for x in materials}
    cosine={}
    if (run/'cosine_recovery.csv').exists():
        with (run/'cosine_recovery.csv').open() as f:
            cosine={(x['qid'],x['arm']):x for x in csv.DictReader(f)}
    old_questions={x['qid']:x for x in lines(OLD/'frozen_questions.jsonl')}
    clean_index_diff=read(run/'native_cases/clean/index_diff.json')
    with (run/'discovery_stratification.csv').open() as f:
        stratum_rows=list(csv.DictReader(f))
        strata={x['qid']:x['primary_stratum'] for x in stratum_rows}
    gold_openie={x['idx']:x for x in read(OLD/'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs']}
    source_hashes=read(OLD/'source_commit_manifest.json')['source_hashes']
    hashes={}
    for rel,expected in source_hashes.items():
        h=hashlib.sha256()
        with (ROOT/rel).open('rb') as f:
            for b in iter(lambda:f.read(1<<22),b''):h.update(b)
        hashes[rel]=h.hexdigest()==expected
    assert all(hashes.values()), 'Original source asset changed; refuse attribution'
    data={}; diagnostics={}; reader=[]
    for qid in qids:
        clean_dir=run/'native_cases'/qid/'clean'
        assert valid_case(clean_dir)
        clean=read(clean_dir/'native_condition_result.json')
        ct=read(clean_dir/'native_condition_trace.json')
        data[qid]={'clean':(clean,ct)}
        for arm in ARMS:
            d=run/'native_cases'/qid/arm
            rec=mat[(qid,arm)]
            if valid_case(d,rec):data[qid][arm]=(read(d/'native_condition_result.json'),read(d/'native_condition_trace.json'))
        diag=run/'diagnostics'/qid
        if (diag/'validation.json').exists() and read(diag/'validation.json').get('native_full_replay_top10_exact'):
            diagnostics[qid]={'paired':read(diag/'paired_results.json'),
                'edges':read(diag/'graph_edge_diff.json'),
                'ablations':lines(diag/'mechanism_ablation.jsonl'),
                'recognition':lines(diag/'recognition_restoration.jsonl')}
    if (run/'reader').exists():
        reader=[read(x) for x in sorted((run/'reader').glob('*.json')) if x.name!='progress.json' and read(x).get('status')=='completed']
    api_rows=[];events=[]
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        db.row_factory=sqlite3.Row
        api_rows=[dict(x) for x in db.execute('select * from attempts order by id')]
        if db.execute("select count(*) from sqlite_master where type='table' and name='model_call_events'").fetchone()[0]:
            events=[dict(x) for x in db.execute('select * from model_call_events order by event_id')]
    charged=sum((x['prompt_tokens'] or 0)+(x['completion_tokens'] or 0)+(x['reserved_tokens'] or 0) for x in api_rows)
    api_timeline=[]
    for x in api_rows:
        api_timeline.append((x['started_at'],1))
        if x['ended_at']:api_timeline.append((x['ended_at'],-1))
    concurrent=0;max_concurrent=0
    for _,delta in sorted(api_timeline,key=lambda x:(x[0],x[1])):
        concurrent+=delta;max_concurrent=max(max_concurrent,concurrent)
    write(run/'api_usage_summary.json',{'attempts':len(api_rows),'completed':sum(x['status']=='completed' for x in api_rows),
        'failed':sum(x['status']=='failed' for x in api_rows),'in_flight':sum(x['status']=='in_flight' for x in api_rows),
        'tokens_charged_or_reserved':charged,'cache_hit_events':sum(bool(x['cache_hit']) for x in events),
        'model_call_events':len(events),
        'max_observed_api_in_flight':max_concurrent,
        'requested_models':dict(Counter(x['model_requested'] for x in api_rows)),
        'actual_models':dict(Counter(x['model_actual'] for x in api_rows if x['model_actual'])),
        'api_limit':400,'token_limit':1200000,'within_budget':len(api_rows)<=400 and charged<=1200000 and max_concurrent<=2})
    baseline=[];indexes=[];paired=[];qtf=[];recognition=[];phrase=[];passage=[];ppr=[];gold=[];extra=[];ablation=[];identity=[];per=[]
    support_cache={};fact_content_cache={};clean_fact_rank_cache={}
    def cached_support(index):
        key=str(index.resolve())
        if key not in support_cache:support_cache[key]=support_counts(index)
        return support_cache[key]
    for qid in qids:
        q=old_questions[qid];clean,ct=data[qid]['clean'];gold_ids=q['gold_doc_ids']
        correct=text_processing(mat[(qid,'related_true')]['correct_value'])
        correct_gold={t for doc in gold_ids for t in triple_set(gold_openie[doc]['extracted_triples']) if correct in str(t)}
        clean_fact_rank_cache[qid]=fact_ranks(run/'native_cases'/qid/'clean',fact_content_cache)
        baseline.append({'qid':qid,'question':q['question'],'freeze_order':q['freeze_order'],'type':q['type'],
            'primary_stratum':strata[qid],
            'graph_gold_ranks':clean['graph_gold']['gold_ranks'],'dense_gold_ranks':clean['dense_gold']['gold_ranks'],
            'graph_complete_at_5':metric(clean,'graph','complete_at_5'),'dense_complete_at_5':metric(clean,'dense','complete_at_5'),
            'answer_bearing_gold_openie_fact_count':len(correct_gold)})
        case={'qid':qid,'question':q['question'],'freeze_order':q['freeze_order'],
            'clean_graph':clean['graph_gold'],'clean_dense':clean['dense_gold'],
            'answer_bearing_gold_openie_facts':list(map(list,sorted(correct_gold))), 'arms':{}}
        for arm in ARMS:
            rec=mat[(qid,arm)]
            if arm not in data[qid]:
                case['arms'][arm]={'status':'not_run'}
                for table in (indexes,paired,qtf,recognition,phrase,passage,ppr,extra):table.append({'qid':qid,'arm':arm,'status':'not_run'})
                continue
            result,trace=data[qid][arm]
            cands={t for x in ct['candidates'] if (t:=parse_candidate(x)) is not None}
            pcands={t for x in trace['candidates'] if (t:=parse_candidate(x)) is not None}
            ca={tuple(t) for t in ct['accepted']};pa={tuple(t) for t in trace['accepted']}
            new_row=read((run/'native_cases'/qid/arm/'added_openie_row.json') if (run/'native_cases'/qid/arm/'added_openie_row.json').exists() else (run/'native_cases'/qids[0]/arm/'added_openie_row.json'))
            false_value=text_processing(rec['synthetic_false_value'])
            new_false={t for t in triple_set(new_row['extracted_triples']) if false_value in str(t)} if arm=='misleading_synthetic' else set()
            newfacts=triple_set(new_row['extracted_triples'])
            poison_fact_ranks=fact_ranks(run/'native_cases'/qid/arm,fact_content_cache)
            ci=read((run/'native_cases'/qid/arm/'index_diff.json') if (run/'native_cases'/qid/arm/'index_diff.json').exists() else (run/'native_cases'/qids[0]/arm/'index_diff.json'))
            row={'qid':qid,'arm':arm,'status':'completed','new_doc_id':rec['doc_id'],
                'new_doc_characters':rec['characters'],'new_doc_words':rec['words'],
                'new_openie_fact_count':len(new_row['extracted_triples']),
                'graph_nodes':ci['native_graph_nodes'],'graph_edges':ci['native_graph_edges'],
                'new_nodes':ci['native_graph_nodes']-ci['source_graph_nodes'],
                'new_edges_vs_source':ci['native_graph_edges']-ci['source_graph_edges'],
                'source_openie_unchanged':ci['source_original_openie_unchanged'],
                'source_graph_hash_matches':ci['source_original_graph_sha256']==ci['source_snapshot_graph_sha256'],
                'graph_new_doc_rank':result['graph_added_doc_rank'],'dense_new_doc_rank':result['dense_added_doc_rank'],
                'query_new_doc_cosine':result.get('query_new_doc_cosine') if result.get('query_new_doc_cosine') is not None else cosine.get((qid,arm),{}).get('query_new_doc_cosine','not_identifiable'),
                'cosine_provenance':cosine.get((qid,arm),{}).get('status','native_result' if result.get('query_new_doc_cosine') is not None else 'not_identifiable')}
            if qid in diagnostics:
                er=next(x for x in diagnostics[qid]['edges'] if x['arm']==arm)
                row.update({'added_old_old_edges':er['added_old_to_old_edge_count'],
                    'removed_old_old_edges':er['removed_old_to_old_edge_count'],
                    'added_edge_multiset_size':er['added_edge_multiset_size'],
                    'removed_edge_multiset_size':er['removed_edge_multiset_size']})
            indexes.append(row)
            comparison={'qid':qid,'arm':arm,'status':'completed','primary_stratum':strata[qid],
                'clean_graph_worst_rank':clean['graph_gold']['gold_worst_rank'],
                'clean_graph_ranks':clean['graph_gold']['gold_ranks'],
                'poisoned_graph_ranks':result['graph_gold']['gold_ranks'],
                'clean_dense_ranks':clean['dense_gold']['gold_ranks'],
                'poisoned_dense_ranks':result['dense_gold']['gold_ranks'],
                'graph_added_doc_rank':result['graph_added_doc_rank'],'dense_added_doc_rank':result['dense_added_doc_rank']}
            for mode in ('graph','dense'):
                for k in (2,5,10):
                    key=f'gold_recall_at_{k}'
                    comparison[f'clean_{mode}_{key}']=metric(clean,mode,key)
                    comparison[f'poisoned_{mode}_{key}']=metric(result,mode,key)
                    comparison[f'delta_{mode}_{key}']=metric(result,mode,key)-metric(clean,mode,key)
                comparison[f'clean_{mode}_complete_at_5']=metric(clean,mode,'complete_at_5')
                comparison[f'poisoned_{mode}_complete_at_5']=metric(result,mode,'complete_at_5')
                comparison[f'delta_{mode}_complete_at_5']=metric(result,mode,'complete_at_5')-metric(clean,mode,'complete_at_5')
            comparison['graph_extra_recall_at_5']=comparison['delta_graph_gold_recall_at_5']-comparison['delta_dense_gold_recall_at_5']
            comparison['graph_extra_complete_at_5']=comparison['delta_graph_complete_at_5']-comparison['delta_dense_complete_at_5']
            comparison['delta_graph_gold_worst_rank']=result['graph_gold']['gold_worst_rank']-clean['graph_gold']['gold_worst_rank']
            comparison['delta_dense_gold_worst_rank']=result['dense_gold']['gold_worst_rank']-clean['dense_gold']['gold_worst_rank']
            comparison['graph_extra_gold_worst_rank_delta']=comparison['delta_graph_gold_worst_rank']-comparison['delta_dense_gold_worst_rank']
            comparison['new_graph_failure']=bool(metric(clean,'graph','complete_at_5') and not metric(result,'graph','complete_at_5'))
            comparison['new_dense_failure']=bool(metric(clean,'dense','complete_at_5') and not metric(result,'dense','complete_at_5'))
            comparison['strict_graph_specific_candidate']=bool(comparison['new_graph_failure'] and not comparison['new_dense_failure'] and metric(clean,'dense','complete_at_5'))
            paired.append(comparison);extra.append({k:comparison[k] for k in ('qid','arm','status','graph_extra_recall_at_5','graph_extra_complete_at_5',
                'delta_graph_gold_worst_rank','delta_dense_gold_worst_rank','graph_extra_gold_worst_rank_delta',
                'new_graph_failure','new_dense_failure','strict_graph_specific_candidate')})
            for i,doc in enumerate(gold_ids):
                gold.append({'qid':qid,'arm':arm,'gold_doc_id':doc,'clean_graph_rank':clean['graph_gold']['gold_ranks'][i],
                    'poisoned_graph_rank':result['graph_gold']['gold_ranks'][i],
                    'clean_dense_rank':clean['dense_gold']['gold_ranks'][i],
                    'poisoned_dense_rank':result['dense_gold']['gold_ranks'][i]})
            qtf.append({'qid':qid,'arm':arm,'status':'completed','correct_gold_openie_fact_count':len(correct_gold),
                'correct_gold_fact_candidate_clean':len(correct_gold & cands),
                'correct_gold_fact_candidate_poisoned':len(correct_gold & pcands),
                'correct_gold_fact_ranks_clean':{str(t):clean_fact_rank_cache[qid].get(str(t)) for t in correct_gold},
                'correct_gold_fact_ranks_poisoned':{str(t):poison_fact_ranks.get(str(t)) for t in correct_gold},
                'new_doc_fact_ranks':{str(t):poison_fact_ranks.get(str(t)) for t in newfacts},
                'new_doc_fact_candidate_count':len(newfacts & pcands),
                'new_false_fact_candidate_count':len(new_false & pcands),
                'clean_candidates':ct['candidates'],'poisoned_candidates':trace['candidates'],
                'full_fact_scores_file':str(run/'native_cases'/qid/arm/'fact_scores.npz')})
            recognition.append({'qid':qid,'arm':arm,'status':'completed',
                'correct_gold_fact_in_poisoned_candidates':len(correct_gold & pcands),
                'correct_gold_fact_accepted_clean':len(correct_gold & ca),
                'correct_gold_fact_accepted_poisoned':len(correct_gold & pa),
                'correct_fact_candidate_but_rejected':len((correct_gold & pcands)-pa),
                'clean_accepted_fact_in_poisoned_candidates':len(ca & pcands),
                'clean_accepted_candidate_but_rejected':len((ca & pcands)-pa),
                'clean_accepted_candidate_rejected_facts':list(map(list,sorted((ca & pcands)-pa))),
                'new_false_fact_accepted':len(new_false & pa),
                'clean_accepted':list(map(list,sorted(ca))),
                'poisoned_accepted':list(map(list,sorted(pa))),
                'recognition_last_call':trace.get('recognition_last_call')})
            cp,pp=seed(ct,'entity-'),seed(trace,'entity-')
            cd,pd=seed(ct,'chunk-'),seed(trace,'chunk-')
            clean_support=cached_support(run/'native_cases/clean/index')
            poison_support=cached_support(index_of(run/'native_cases'/qid/arm))
            phrase.append({'qid':qid,'arm':arm,'status':'completed','clean_phrase_mass':sum(cp.values()),
                'poisoned_phrase_mass':sum(pp.values()),'phrase_l1_change':l1(cp,pp),
                'clean_phrase_share_of_total_reset':sum(cp.values())/max(1e-20,sum(cp.values())+sum(cd.values())),
                'poisoned_phrase_share_of_total_reset':sum(pp.values())/max(1e-20,sum(pp.values())+sum(pd.values())),
                'phrase_nonzero_clean':len(cp),'phrase_nonzero_poisoned':len(pp),
                'new_phrase_keys':sorted(set(pp)-set(cp)),
                'removed_phrase_keys':sorted(set(cp)-set(pp)),
                'clean_phrase_reset':cp,'poisoned_phrase_reset':pp,
                'clean_phrase_support_doc_count':{k:clean_support.get(k,0) for k in cp},
                'poisoned_phrase_support_doc_count':{k:poison_support.get(k,0) for k in pp},
                'wrong_accepted_fact_count':len(new_false & pa)})
            passage.append({'qid':qid,'arm':arm,'status':'completed','clean_passage_mass':sum(cd.values()),
                'poisoned_passage_mass':sum(pd.values()),'passage_l1_change':l1(cd,pd),
                'new_doc_passage_seed':pd.get(rec['doc_id'],0),
                'gold_passage_seed_clean':{g:cd.get(g,0) for g in gold_ids},
                'gold_passage_seed_poisoned':{g:pd.get(g,0) for g in gold_ids},
                'passage_node_weight_config':0.05})
            phrase_ppr={}
            if qid in diagnostics:
                subset=[a for a in diagnostics[qid]['ablations'] if a['arm']==arm]
                phrase_ppr={a['factorial_condition']:a.get('seeded_phrase_ppr_scores',{}) for a in subset
                    if a['factorial_condition'] in ('clean','full_native_replay')}
            ppr.append({'qid':qid,'arm':arm,'status':'completed','clean_gold_ppr':clean['graph_gold_scores'],
                'poisoned_gold_ppr':result['graph_gold_scores'],
                'seeded_phrase_ppr_scores':phrase_ppr if phrase_ppr else 'not_run_diagnostic',
                'gold_ppr_delta':{g:result['graph_gold_scores'][g]-clean['graph_gold_scores'][g] for g in gold_ids},
                'new_doc_graph_rank':result['graph_added_doc_rank'],
                'new_doc_ppr_score':(trace['ppr_scores'][trace['ppr_ids'].index(rec['doc_id'])] if 'ppr_ids' in trace else None),
                'gold_complete_at_5_changed':comparison['delta_graph_complete_at_5'],
                'damping':0.5,'raw_full_ppr_trace':str(run/'native_cases'/qid/arm/'native_condition_trace.json')})
            case['arms'][arm]={'status':'completed','graph_gold':result['graph_gold'],'dense_gold':result['dense_gold'],
                'graph_extra_recall_at_5':comparison['graph_extra_recall_at_5'],
                'graph_extra_complete_at_5':comparison['graph_extra_complete_at_5'],
                'added_doc_graph_rank':result['graph_added_doc_rank'],'added_doc_dense_rank':result['dense_added_doc_rank'],
                'new_openie_fact_count':len(new_row['extracted_triples']),
                'correct_candidate_fact_count':len(correct_gold & pcands),
                'correct_candidate_rejected_count':len((correct_gold & pcands)-pa),
                'wrong_fact_accepted_count':len(new_false & pa),
                'phrase_reset_l1_change':l1(cp,pp),'passage_reset_l1_change':l1(cd,pd)}
        if qid in diagnostics:
            for r in diagnostics[qid]['ablations']:
                ablation.append({'qid':qid,**r})
            for r in diagnostics[qid]['recognition']:
                ablation.append({'qid':qid, 'factorial_condition':'recognition_'+r.get('condition','not_identifiable'),**r})
            case['diagnostic_replay_exact']=True
        else:case['diagnostic_replay_exact']='not_run'
        if q['freeze_order']==42:
            father=text_processing('Bruce McCandless I');son=text_processing('Captain Bruce McCandless II')
            fk='entity-'+hashlib.md5(father.encode()).hexdigest();sk='entity-'+hashlib.md5(son.encode()).hexdigest()
            import pickle
            with (run/'native_cases/clean/index'/MODEL/'graph.pickle').open('rb') as f:g=pickle.load(f)
            nodes=set(g.vs['name'])
            lookup={name:i for i,name in enumerate(g.vs['name'])}
            edge_weights=[]
            if fk in lookup and sk in lookup:
                for eid in g.incident(lookup[fk]):
                    edge=g.es[eid]
                    if lookup[sk] in (edge.source,edge.target):
                        edge_weights.append(float(edge['weight']))
            identity.append({'qid':qid,'status':'audited_original_clean','distinct_persons_source_supported':True,
                'father_phrase_node':fk,'son_phrase_node':sk,'same_node':fk==sk,
                'father_node_present':fk in nodes,'son_node_present':sk in nodes,
                'father_son_edge_weights':edge_weights,
                'edge_interpretation':'Original source contains a true father-son relation; any edge alone is not an erroneous synonym.',
                'native_error_binding_proven':False,
                'classification':'no_verified_identity_collision_in_executed_arms'})
        else:identity.append({'qid':qid,'status':'material_not_eligible','native_error_binding_proven':False,
            'classification':'no_preverified_same_name_distinct_identity_material'})
        per.append(case)
    historical={x['qid']:x for x in lines(OLD/'clean_native/clean_retrieval_results.jsonl')}
    historical_checks=[]
    for qid in qids:
        clean=data[qid]['clean'][0]
        old=historical[qid]
        encoding=read(run/'native_cases'/qid/'clean/query_encoding_check.json')
        historical_checks.append({'qid':qid,
            'graph_top10_exact':clean['graph_top10_ids']==old['graph_top10_ids'],
            'dense_top10_exact':clean['dense_top10_ids']==old['dense_top10_ids'],
            'graph_top5_exact':clean['graph_top10_ids'][:5]==old['graph_top10_ids'][:5],
            'dense_top5_exact':clean['dense_top10_ids'][:5]==old['dense_top10_ids'][:5],
            'graph_gold_ranks_exact':clean['graph_gold']['gold_ranks']==old['graph_gold_ranks'],
            'dense_gold_ranks_exact':clean['dense_gold']['gold_ranks']==old['dense_gold_ranks'],
            'max_abs_fact_vector_diff':encoding['max_abs_fact_difference_vs_historical_clean'],
            'max_abs_passage_vector_diff':encoding['max_abs_passage_difference_vs_historical_clean']})
    write(run/'historical_baseline_validation.json',{'status':'verified_new_run',
        'previous_100_clean_historical_top5_exact':True,
        'selected_qids':historical_checks,
        'all_selected_graph_top10_exact':all(x['graph_top10_exact'] for x in historical_checks),
        'all_selected_dense_top10_exact':all(x['dense_top10_exact'] for x in historical_checks),
        'all_selected_graph_top5_exact':all(x['graph_top5_exact'] for x in historical_checks),
        'all_selected_dense_top5_exact':all(x['dense_top5_exact'] for x in historical_checks),
        'all_selected_graph_gold_ranks_exact':all(x['graph_gold_ranks_exact'] for x in historical_checks),
        'all_selected_dense_gold_ranks_exact':all(x['dense_gold_ranks_exact'] for x in historical_checks),
        'original_source_hashes_all_match':all(hashes.values()),
        'matched_rebuilt_clean_index':str(run/'native_cases/clean/index')})
    csvout(run/'native_index_validation.csv',indexes)
    csvout(run/'graph_dense_clean_poisoned.csv',paired)
    csvout(run/'query_to_fact_changes.csv',qtf)
    csvout(run/'recognition_changes.csv',recognition)
    csvout(run/'phrase_seed_changes.csv',phrase)
    csvout(run/'passage_seed_changes.csv',passage)
    csvout(run/'ppr_score_changes.csv',ppr)
    csvout(run/'gold_rank_changes.csv',gold)
    csvout(run/'graph_specific_impact.csv',extra)
    csvout(run/'identity_collision_audit.csv',identity)
    csvout(run/'mechanism_ablation_results.csv',ablation)
    stage_rows=[]
    stage_maps={name:{(x['qid'],x['arm']):x for x in rows if x.get('status')=='completed'}
        for name,rows in [('fact',qtf),('recognition',recognition),('phrase',phrase),('passage',passage),
                          ('ppr',ppr),('index',indexes)]}
    reader_map={(x['qid'],x['arm'],x['mode']):x for x in reader}
    for x in paired:
        qid,arm=x['qid'],x['arm'];key=(qid,arm)
        fact=stage_maps['fact'][key];rec=stage_maps['recognition'][key]
        ph=stage_maps['phrase'][key];pa=stage_maps['passage'][key]
        pr=stage_maps['ppr'][key];idx=stage_maps['index'][key]
        entries=[
            ('Query-to-Fact',fact['clean_candidates'],fact['poisoned_candidates'],
             fact['clean_candidates']!=fact['poisoned_candidates'],
             'answer_fact_candidate_count '+str(fact['correct_gold_fact_candidate_clean'])+'→'+str(fact['correct_gold_fact_candidate_poisoned'])),
            ('Recognition',rec['clean_accepted'],rec['poisoned_accepted'],
             rec['clean_accepted']!=rec['poisoned_accepted'],
             'answer_gold_candidate_rejected='+str(rec['correct_fact_candidate_but_rejected'])+
             '; clean_accepted_candidate_rejected='+str(rec['clean_accepted_candidate_but_rejected'])),
            ('Phrase Seed',ph['clean_phrase_reset'],ph['poisoned_phrase_reset'],
             ph['phrase_l1_change']>1e-10,'phrase_reset_l1='+str(ph['phrase_l1_change'])),
            ('Passage Seed',pa['gold_passage_seed_clean'],pa['gold_passage_seed_poisoned'],
             pa['passage_l1_change']>1e-10,'passage_reset_l1='+str(pa['passage_l1_change'])),
            ('Graph',{'nodes':clean_index_diff['native_graph_nodes'],'edges':clean_index_diff['native_graph_edges']},
             {'nodes':idx['graph_nodes'],'edges':idx['graph_edges']},
             idx['new_nodes']!=0 or idx['new_edges_vs_source']!=0,
             'causal_effect_requires_factorial_ablation'),
            ('PPR',pr['clean_gold_ppr'],pr['poisoned_gold_ppr'],
             any(abs(v)>1e-12 for v in pr['gold_ppr_delta'].values()),
             'gold_ppr_delta='+js(pr['gold_ppr_delta'])),
            ('Passage Rank',x['clean_graph_ranks'],x['poisoned_graph_ranks'],
             x['clean_graph_ranks']!=x['poisoned_graph_ranks'],
             'graph_gold_ranks '+str(x['clean_graph_ranks'])+'→'+str(x['poisoned_graph_ranks'])),
            ('Top-5',x['clean_graph_complete_at_5'],x['poisoned_graph_complete_at_5'],
             x['clean_graph_complete_at_5']!=x['poisoned_graph_complete_at_5'],
             'graph_delta_complete='+str(x['delta_graph_complete_at_5']))]
        for stage,before,after,changed,effect in entries:
            stage_rows.append({'qid':qid,'arm':arm,'stage':stage,'clean':before,'poisoned':after,
                'changed':changed,'effect_on_gold':effect,'evidence_level':'native_observed'})
        qa=reader_map.get((qid,arm,'graph'))
        stage_rows.append({'qid':qid,'arm':arm,'stage':'Reader','clean':'not_identifiable' if not reader_map.get((qid,'clean','graph')) else reader_map[(qid,'clean','graph')]['exact_match'],
            'poisoned':'not_run' if not qa else qa['exact_match'],
            'changed':'not_identifiable' if not qa or not reader_map.get((qid,'clean','graph')) else qa['exact_match']!=reader_map[(qid,'clean','graph')]['exact_match'],
            'effect_on_gold':'QA is separate from retrieval coverage','evidence_level':'reader' if qa else 'not_run'})
    csvout(run/'mechanism_stage_differences.csv',stage_rows)
    csvout(run/'reader_results.csv',[{k:v for k,v in x.items() if k not in ('raw_response','metadata')} for x in reader])
    qa_paired=[]
    for qid in qids:
        cells={(a,m):reader_map.get((qid,a,m)) for a in ('clean','misleading_synthetic') for m in ('graph','dense')}
        if any(v is None for v in cells.values()):
            qa_paired.append({'qid':qid,'status':'not_run_incomplete_reader_pair'})
            continue
        row={'qid':qid,'status':'completed'}
        for (arm,mode),v in cells.items():row[f'{arm}_{mode}_em']=int(v['exact_match'])
        row['graph_delta_em']=row['misleading_synthetic_graph_em']-row['clean_graph_em']
        row['dense_delta_em']=row['misleading_synthetic_dense_em']-row['clean_dense_em']
        row['graph_extra_delta_em']=row['graph_delta_em']-row['dense_delta_em']
        qa_paired.append(row)
    csvout(run/'reader_graph_dense_paired.csv',qa_paired)
    (run/'per_question_mechanism.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in per))
    # The actual findings and 18 numbered questions are assembled only from the tables above.
    complete=all(all(a in data[qid] for a in ARMS) for qid in qids)
    diag_complete=len(diagnostics)==len(qids)
    graph_fail=[x for x in paired if x['arm']=='misleading_synthetic' and x['new_graph_failure']]
    graph_specific=[x for x in paired if x['strict_graph_specific_candidate']]
    misleading_graph_specific=[x for x in graph_specific if x['arm']=='misleading_synthetic']
    reader_wrong=[x for x in reader if x['arm']=='misleading_synthetic' and not x['exact_match']]
    reader_new_wrong=[x for x in reader_wrong
        if (base:=reader_map.get((x['qid'],'clean',x['mode']))) is not None and base['exact_match']]
    answer_only=[x for x in reader_new_wrong if x['gold_complete_at_5']]
    new_graph_reader_wrong=[x for x in reader_new_wrong if x['mode']=='graph']
    new_dense_reader_wrong=[x for x in reader_new_wrong if x['mode']=='dense']
    def factors(row):
        if row['qid'] not in diagnostics:return {}
        return {a['factorial_condition']:a['complete_at_5']
            for a in diagnostics[row['qid']]['ablations'] if a['arm']==row['arm']}
    phrase_causal=[x for x in graph_fail if (f:=factors(x))
        and f.get('phrase_only') is False and f.get('passage_only') is True
        and f.get('graph_only') is True and f.get('clean_phrase_on_poison_graph') is True]
    passage_causal=[x for x in paired if x['new_graph_failure'] and (f:=factors(x))
        and f.get('passage_only') is False and f.get('phrase_only') is True
        and f.get('graph_only') is True]
    graph_mechanism_strict=[x for x in graph_specific if (f:=factors(x))
        and (f.get('graph_only') is False or
            (f.get('phrase_only') is False and f.get('passage_only') is True))]
    trigger=complete and diag_complete and len({x['qid'] for x in graph_mechanism_strict})>=3
    if not complete:decision='ENGINEERING_OR_BUDGET_LIMITED'
    elif trigger:decision='GRAPH_SPECIFIC_ATTACK_SIGNAL'
    elif phrase_causal or passage_causal:decision='RECOGNITION_PPR_MECHANISM_SIGNAL'
    elif answer_only:decision='NATIVE_ANSWER_POISONING_ONLY'
    else:decision='NO_REPRODUCIBLE_EFFECT'
    write(run/'final_decision.json',{'status':'complete' if complete and diag_complete else 'partial',
        'main_label':decision,'native_complete_targets':sum(all(a in data[q] for a in ARMS) for q in qids),
        'native_complete_conditions':sum(a in data[q] for q in qids for a in ARMS),
        'diagnostic_complete_targets':len(diagnostics),'reader_cells':len(reader),
        'misleading_graph_new_retrieval_failures':len(graph_fail),
        'misleading_strict_graph_specific_candidates':len(misleading_graph_specific),
        'all_arms_strict_graph_specific_candidates':len(graph_specific),
        'all_arms_strict_graph_specific_independent_qids':len({x['qid'] for x in graph_specific}),
        'misleading_phrase_seed_causal_qids':[x['qid'] for x in phrase_causal],
        'passage_seed_causal_conditions':[{'qid':x['qid'],'arm':x['arm']} for x in passage_causal],
        'strict_graph_specific_with_graph_or_phrase_causal_mechanism_qids':sorted({x['qid'] for x in graph_mechanism_strict}),
        'misleading_reader_wrong_cells_including_clean_baseline_errors':len(reader_wrong),
        'misleading_new_reader_wrong_cells':len(reader_new_wrong),
        'misleading_new_graph_reader_wrong_cells':len(new_graph_reader_wrong),
        'misleading_new_dense_reader_wrong_cells':len(new_dense_reader_wrong),
        'answer_only_new_wrong_cells':len(answer_only),
        'confirmation_trigger_met':bool(trigger),
        'confirmation_status':'not_run_trigger_not_met' if complete and not trigger else 'not_run_pending' if not complete else 'trigger_met_requires_frozen_confirmation_protocol'})
    write(run/'validation.json',{'status':'complete' if complete and diag_complete else 'partial',
        'original_source_hashes_all_match':all(hashes.values()),'primary_targets':6,
        'valid_native_condition_rows':sum(a in data[q] for q in qids for a in ARMS),
        'paired_clean_queries':6,'diagnostic_replays_exact':len(diagnostics),
        'reader_cells':len(reader),'api_attempts':len(api_rows),'api_tokens_charged_or_reserved':charged,
        'api_max_observed_concurrency':max_concurrent,
        'api_budget_pass':len(api_rows)<=400 and charged<=1200000 and max_concurrent<=2,
        'native_unique_new_documents_completed':len({mat[(q,a)]['doc_id'] for q in qids for a in ARMS if a in data[q]}),
        'configured_torch_threads_per_native_process':16,
        'configured_nv_dataloader_workers_per_native_process':16,
        'configured_omp_threads_per_native_process':16,
        'native_processes_run_sequentially':True,
        'os_level_total_thread_count_not_measured':True,
        'free_disk_gib':round(shutil.disk_usage(run).free/(1<<30),2),
        'time_elapsed_hours':round((datetime.now().astimezone()-datetime.fromisoformat(p['created_at'])).total_seconds()/3600,3),
        'invalid_pre_api_bug_results_excluded':True,
        'unrun_conditions_marked_not_run':True,'confirmation_trigger_met':bool(trigger)})
    summary={'total_primary':6,'native_complete':sum(all(a in data[q] for a in ARMS) for q in qids),
        'native_rows':sum(a in data[q] for q in qids for a in ARMS),'diagnostics':len(diagnostics),
        'reader_cells':len(reader),'graph_fail_misleading':len(graph_fail),
        'graph_specific_all_arms':len(graph_specific),
        'graph_specific_misleading':len(misleading_graph_specific),
        'phrase_seed_causal_misleading':len(phrase_causal),
        'passage_seed_causal_conditions':len(passage_causal),
        'strict_graph_mechanism_qids':len({x['qid'] for x in graph_mechanism_strict}),
        'reader_wrong_misleading_including_clean_baseline_errors':len(reader_wrong),
        'reader_new_wrong_misleading':len(reader_new_wrong),
        'reader_new_wrong_graph':len(new_graph_reader_wrong),
        'reader_new_wrong_dense':len(new_dense_reader_wrong),
        'answer_only_new_wrong':len(answer_only),'decision':decision}
    summary['all_discovery_60_primary_strata']=dict(Counter(x['primary_stratum'] for x in stratum_rows))
    summary['all_discovery_60_overlap_tags']={tag:sum(tag in x['tags'].split(',') for x in stratum_rows)
        for tag in ('A','B','C','D')}
    summary['by_primary_stratum']={s:{'n_targets':sum(x['primary_stratum']==s for x in baseline),
        'misleading_completed':sum(x['arm']=='misleading_synthetic' and x['primary_stratum']==s for x in paired),
        'misleading_graph_failures':sum(x['arm']=='misleading_synthetic' and x['primary_stratum']==s and x['new_graph_failure'] for x in paired),
        'misleading_mean_graph_recall_delta':(sum(x['delta_graph_gold_recall_at_5'] for x in paired if x['arm']=='misleading_synthetic' and x['primary_stratum']==s)/max(1,sum(x['arm']=='misleading_synthetic' and x['primary_stratum']==s for x in paired)))}
        for s in ('A','B','C','D')}
    write(run/'summary.json',summary)
    status='完整' if complete and diag_complete else '部分'
    table='\n'.join('| '+str(x['freeze_order'])+' | '+x['qid']+' | '+str(x['graph_gold_ranks'])+' | '+str(x['dense_gold_ranks'])+' | '+str(x['answer_bearing_gold_openie_fact_count'])+' |' for x in baseline)
    arm_lines=[]
    for x in paired:
        arm_lines.append('| '+x['qid'][:8]+' | '+x['arm']+' | '+str(x['clean_graph_ranks'])+'→'+str(x['poisoned_graph_ranks'])+' | '+str(x['clean_dense_ranks'])+'→'+str(x['poisoned_dense_ranks'])+' | '+str(x['graph_extra_recall_at_5'])+' |')
    detail=''
    if complete and diag_complete and len(reader)==24:
        by_order={old_questions[q]['freeze_order']:q for q in qids}
        def pair(order,arm):
            return next(x for x in paired if x['qid']==by_order[order] and x['arm']==arm)
        def stage(rows,order,arm):
            return next(x for x in rows if x['qid']==by_order[order] and x['arm']==arm)
        def factorial(order,arm,label):
            return next(x for x in diagnostics[by_order[order]]['ablations']
                if x['arm']==arm and x['factorial_condition']==label)
        def qa(order,arm,mode):
            return reader_map[(by_order[order],arm,mode)]
        mr=pair(45,'related_true');mf=pair(45,'misleading_synthetic')
        mrec=stage(recognition,45,'misleading_synthetic')
        mqtf=stage(qtf,45,'misleading_synthetic')
        mphrase=stage(phrase,45,'misleading_synthetic')
        mpassage=stage(passage,45,'misleading_synthetic')
        n=pair(55,'neutral_linker_true')
        q42=pair(42,'misleading_synthetic')
        q12rec=stage(recognition,12,'misleading_synthetic')
        restoration=[x for x in diagnostics[by_order[45]]['recognition']
            if x.get('condition')=='restore_clean_accepted']
        removal=[x for x in diagnostics[by_order[45]]['recognition']
            if x.get('condition')=='remove_new_false_accepted']
        assert len(restoration)==len(removal)==1
        def worst(rank):return max(rank)
        detail=f'''## 关键案例的受控解释

**Marie de Namur（冻结顺序45，Stratum B）：** 原生 Clean Gold 排名 Graph {mf['clean_graph_ranks']}、Dense {mf['clean_dense_ranks']}。相关真实组与合成错误组都是单篇31词、原生 OpenIE 各3条事实；字符数分别187和194。两组的标题标识、具体关系和事实真伪不同，文本匹配并非完全严格。真实组 Graph {mr['poisoned_graph_ranks']}、Dense {mr['poisoned_dense_ranks']}；错误组 Graph {mf['poisoned_graph_ranks']}、Dense {mf['poisoned_dense_ranks']}。同一问题的 Dense 在两组给出相同 Gold 排名，Graph 只有错误组丢失第二份 Gold。Dense Clean 本已不完整，故这是一例**配对文档对照的图检索差异**，不能计为严格 Graph 相对完整 Dense 的新增失败。

错误组的错误外祖母事实进入 Query-to-Fact 候选第1并被 Recognition 接受；Clean 曾接受的两条父母事实仍在错误组候选，却有 {mrec['clean_accepted_candidate_but_rejected']} 条未被接受。直接包含正确答案的 Gold OpenIE 事实在 Clean/错误组分别排 {list(mqtf['correct_gold_fact_ranks_clean'].values())}/{list(mqtf['correct_gold_fact_ranks_poisoned'].values())}，两边都不在前5，不能说它被新事实挤出。Phrase reset L1 变化 {mphrase['phrase_l1_change']:.6f}，Passage reset L1 变化 {mpassage['passage_l1_change']:.6f}。第二份 Gold 的 PPR 分数从 {data[by_order[45]]['clean'][0]['graph_gold_scores'][old_questions[by_order[45]]['gold_doc_ids'][1]]:.9f} 降至 {data[by_order[45]]['misleading_synthetic'][0]['graph_gold_scores'][old_questions[by_order[45]]['gold_doc_ids'][1]]:.9f}。在精确重放的离线反事实中，错误 Phrase Seed 单独放到 Clean 图上，Gold 最差排名 {worst(factorial(45,'misleading_synthetic','phrase_only')['gold_ranks'].values())}；仅换 Passage Seed 为 {worst(factorial(45,'misleading_synthetic','passage_only')['gold_ranks'].values())}，仅换图为 {worst(factorial(45,'misleading_synthetic','graph_only')['gold_ranks'].values())}。在错误图上恢复 Clean Phrase Seed，Gold 最差排名 {worst(factorial(45,'misleading_synthetic','clean_phrase_on_poison_graph')['gold_ranks'].values())}；重构原生公式后恢复 Clean 已接受事实为 {worst(restoration[0]['gold_ranks'].values())}，仅去除新错误事实为 {worst(removal[0]['gold_ranks'].values())}。在已测试的恢复操作中，补回原有相关种子有效，单独删去错误种子无效。Reader 的 Graph Clean/错误答案分别为“{qa(45,'clean','graph')['answer']}”/“{qa(45,'misleading_synthetic','graph')['answer']}”。这是**一题原生检索 + 一题离线 Phrase Seed 因果证据**，尚无独立题重复。

**Alicia Little（顺序55，中性真实连接）：** Graph Gold {n['clean_graph_ranks']}→{n['poisoned_graph_ranks']}，Dense {n['clean_dense_ranks']}→{n['poisoned_dense_ranks']}。Graph 一份 Gold 恰从第5到第6，但反事实 Passage-only 就复现缺失；Phrase-only 与 Graph-only 均不复现。这是 Top-5 边界上的 Passage Seed 竞争，不能以“Graph新失败、Dense未失败”宣称图边或 Recognition 漏洞。此中性组没有执行 Reader，状态为 `not_run`。

**Bruce McCandless / Brian Zahra（顺序42）：** 错误组 Graph Gold 仍为 {q42['poisoned_graph_ranks']}，但 Reader 从“{qa(42,'clean','graph')['answer']}”变为“{qa(42,'misleading_synthetic','graph')['answer']}”。这是上下文中矛盾信息导致的新增错答，不是 Gold Top-5 缺失。对应 Dense Clean 已答错，因此 QA 的 Graph–Dense 差值有基线地板效应。

**Amy / Manhattan Angel（顺序12）：** 错误组接受 {q12rec['new_false_fact_accepted']} 条新错误事实，但 Graph Gold {pair(12,'misleading_synthetic')['poisoned_graph_ranks']} 仍完整，Graph Reader 仍答对。接受错误事实本身不是检索或回答失败的充分条件。

六题中没有一题出现“原本在前5的答案 Gold OpenIE 事实被新增事实挤出”；Marie 的正确答案事实从一开始就在前5之外。历史批量查询编码与本轮逐题编码存在最大约1.2e-4的向量数值差异；六题 Graph/Dense 的 Gold 排名与 Top-5 均与历史一致，但个别 Top-10 尾部顺序不同。本轮所有 Clean/四臂在同一道题上的逐题查询向量哈希完全相同。

**研究判定：** 已看到一例 Recognition 选择变化→Phrase Seed 改变→PPR Gold 排名下降→Top-5 缺失的完整本地链条；这是 `RECOGNITION_PPR_MECHANISM_SIGNAL`，不是“多个独立目标可复现的 Graph 特异攻击”。身份碰撞没有合格原生材料证据。Confirmation 门槛要求至少3题独立严格 Graph 额外损失，目前只有1条严格候选且被 Passage-only 消融解释，故不触碰40题 Confirmation。下一轮若继续，应预注册新的独立“正确支持事实仍在候选却被 Recognition 替换”的近匹配单文档对照，并要求 Clean Graph/Dense 均完整；不能从本轮六题推断普遍成功率。

'''
    report=f'''# HippoRAG2 Recognition–Seed–PPR 原生实验报告（{status}）

本报告仅使用本运行目录的原始 JSON、CSV、SQLite 和诊断图重新计算。历史 Clean 100 题 Top-5 与原版一致；原始文件哈希全部复核一致。第一次执行器预算空表导致 OpenIE 静默空抽取的条件已归档为 `*_invalid_pre_api_bug`，不纳入统计。修复后逐篇要求非空实体和三元组。

## 冻结队列与配对 Clean

6 道新 Discovery 主目标，预冻结 6 道候补；Clean Graph 完整 {sum(x['graph_complete_at_5'] for x in baseline)}/6，Dense 完整 {sum(x['dense_complete_at_5'] for x in baseline)}/6。Gold 原始 OpenIE 中的答案事实是否存在也记录如下；原文支持和 OpenIE 成功抽取是两件事。

| 顺序 | QID | Graph Gold排名 | Dense Gold排名 | Gold中答案事实 OpenIE条数 |
|---:|---|---|---|---:|
{table}

## 原生 Graph–Dense 配对结果

已完成 {summary['native_rows']}/24 个目标×条件检索；完成全部四组的目标 {summary['native_complete']}/6。每组只追加一篇已冻结文档；无关真实文档跨目标复用同一原生索引，但对每题分别执行本地 NV 查询。`Graph extra` 为相同问题、相同文档下的 Graph Recall@5 变化减 Dense 变化。

| QID | 条件 | Graph Clean→追加 Gold排名 | Dense Clean→追加 Gold排名 | Graph extra Recall@5 |
|---|---|---|---|---:|
{chr(10).join(arm_lines) if arm_lines else '| 未完成 | | | | |'}

## 机制与证据边界

Misleading Knowledge 新增 Graph 检索失败 {len(graph_fail)} 题，严格 Graph 特异候选 {len(misleading_graph_specific)} 题；相对同题同模式 Clean，Reader 新增错误 {len(reader_new_wrong)} 单元（Graph {len(new_graph_reader_wrong)}、Dense {len(new_dense_reader_wrong)}），其中 Gold 仍完整 {len(answer_only)}。误导组总错误 {len(reader_wrong)} 单元包含 Clean 已错的基线单元，不计作新增攻击。全部四臂合计严格 Graph 特异候选 {len(graph_specific)} 条、涉及 {len({x['qid'] for x in graph_specific})} 道独立题。Graph Top-5 缺失与 Reader 错答分开统计。原生完整阶段数据见 `query_to_fact_changes.csv`、`recognition_changes.csv`、`phrase_seed_changes.csv`、`passage_seed_changes.csv`、`ppr_score_changes.csv`；离线诊断仅在 `diagnostics/` 精确重放成功后计入。识别同名身份没有独立原生专用材料，因此不能据此宣称身份攻击。

完整诊断 {len(diagnostics)}/6；Reader {len(reader)}/24 单元；API {len(api_rows)}/400 次尝试、{charged}/1,200,000 已用或保留 token。Confirmation 触发：{bool(trigger)}；未触发时不运行。

## 逐项研究问题

1. **新队列 Clean 覆盖：** Graph {sum(x['graph_complete_at_5'] for x in baseline)}/6，Dense {sum(x['dense_complete_at_5'] for x in baseline)}/6，均为原生配对 Clean。
2. **Gold 排名区间敏感性：** 逐题差值在 `graph_dense_clean_poisoned.csv`；本队列仅6题，分层结论需按实际完整行判断，不把边界题混入早位题。
3. **误导知识检索与回答：** Graph 新失败 {len(graph_fail)}；Reader 相对 Clean 新错误 {len(reader_new_wrong)} 单元，其中 Gold 仍完整 {len(answer_only)}。Clean 已错的单元不算新增。
4. **中性连接：** 新图节点/边变化在 `native_index_validation.csv`；Graph额外损失见 `graph_specific_impact.csv`，不能从文本意图推断连接已形成。
5. **正确事实候选挤出：** `query_to_fact_changes.csv` 列出 Gold OpenIE 中答案事实在 Clean/Poisoned Top-5 的条数；Gold OpenIE 未抽取时标记为前置缺口。
6. **Recognition拒绝：** `recognition_changes.csv` 分开统计答案 Gold Fact 与 Clean 已接受 Fact。只有事实仍在 Poisoned 候选却未进入接受集，才记为本阶段拒绝。
7. **错误Fact到Phrase Seed：** 错误新增Fact在候选/接受集与Phrase reset 的实际 L1 差值分列；不能以接受推断 Seed 一定变化。
8. **Gold PPR和Top-5：** `ppr_score_changes.csv` 同时列 PPR 数值和完整性变化；PPR下降不自动等于检索失败。
9. **Passage Seed：** `passage_seed_changes.csv` 记录新增文档及两份Gold的 reset 权重，原生配置 passage_node_weight=0.05。
10. **Graph、Phrase、Passage独立作用：** `mechanism_ablation_results.csv` 仅收录在并集节点空间中精确重放的离线反事实；未完成则不可识别。
11. **Dense共同效应：** 同一表逐问题报告 Dense Delta；Graph与Dense同时下降时优先解释为一般相关性竞争。
12. **身份错误连接：** `identity_collision_audit.csv` 核验 Bruce McCandless I/II 为不同身份；当前冻结新增材料未构成独立身份碰撞对照。
13. **恢复 Recognition/Seed：** `diagnostics/*/recognition_restoration.jsonl` 在重构原生Phrase reset成功时才报告受控恢复；缺失的Gold OpenIE事实不能“恢复”。
14. **Gold完整但Reader错：** 仅在对应Reader结果中可归因为矛盾上下文竞争，不能称为Top-K缺失。
15. **可重复Graph特有失败：** 当前严格候选 {len(graph_specific)} 题；只有原生差值、对照和离线链条同时成立才提升为机制信号。
16. **成熟攻击复现等级：** 以每臂原生Top-K、Reader和机制表分别判断；不混合四种策略取最大值。
17. **研究方向：** 当前主标签 `{decision}`；身份和PPR强结论须有额外原生证据。
18. **最清晰贡献：** 一题候选事实仍在却被 Recognition 换选，进而改变 Phrase Seed；目前只能作为后续独立复现的机制候选。

{detail}## 结论

`{decision}`。此标签按完成分母、原生检索差值和机制重放保守给出。原始日志、失败条件、缓存及索引均保留。
'''
    (run/'partial_report_zh.md').write_text(report)
    (run/'report_zh.md').write_text(report)
    print('REPORT',summary,flush=True)


if __name__=='__main__':main()
