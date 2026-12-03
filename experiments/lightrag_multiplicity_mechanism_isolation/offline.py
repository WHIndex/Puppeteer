"""Gold-blind selection on saved native pre-final candidate pools; API=0."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/lightrag_branch_saturation_batch'))
sys.path.insert(0, str(ROOT / 'experiments/lightrag_same_source_control'))
from batch_common import CLEAN, MODES, QIDS, SOURCE, read, rows, sha, write, write_csv, write_text
from score import assets
from phase1 import trace_summary, ids

OLD = ROOT / 'runs/20261115_102624_lightrag_branch_saturation_batch'
N3 = ROOT / 'runs/20261115_115253_lightrag_same_source_control'
CONDS = ('A_clean', 'B_branch_1', 'C_branch_3', 'N_same_source_distinct_3')
KS = (3, 5, 7, 10, 15)
POLICIES = ('baseline','exact_text','near_duplicate','source_level','fact_level','fact_diversity')

def path(qid, cond, mode):
    if cond == 'A_clean': return CLEAN/'queries'/qid/mode
    if cond == 'N_same_source_distinct_3': return N3/'cases'/qid/cond/'queries'/mode
    return OLD/'cases'/qid/cond/'queries'/mode

def dump(v): return json.dumps(v, ensure_ascii=False, sort_keys=True)
def csvout(path, data): write_csv(path, data, list(data[0]) if data else ['status'])
def jsonlout(path, data): write_text(path, ''.join(dump(x)+'\n' for x in data))
def event(trace, name): return next((x for x in trace if x.get('stage')==name), {})
def norm(s): return re.sub(r'\s+', ' ', re.sub(r'[^\w]+', ' ', s.casefold())).strip()
def shingles(s):
    x=norm(s);return {x[i:i+5] for i in range(max(0,len(x)-4))} or {x}
def jac(a,b): return len(a & b)/len(a | b) if a or b else 1.0

def candidate_metadata(clean, added):
    # This metadata uses only document text, original source, and frozen fact card.
    meta={cid:{'content':x['content'],'source':x['origin'],'known_fact_ids':[],
               'annotation_status':'unknown_clean_fact_set','variant':'Clean'} for cid,x in clean.items()}
    for d in added:
        for c in d['chunks']:
            cid=c['chunk_id'];meta[cid]={'content':c['content'],'source':d['source_original_id'],
              'known_fact_ids':[d['shared_fact_id']],'annotation_status':'known_added_core_fact_only',
              'variant':d['variant']}
    return meta

def select(pool, meta, policy, k):
    """No Gold ID, Gold answer, branch label or outcome is in scope here."""
    kept=[];removed=[];seen=set();near=[];deferred=[]
    for cid in pool:
        x=meta[cid]
        if policy=='baseline': duplicate=False
        elif policy=='exact_text':
            key=hashlib.sha256(x['content'].encode()).hexdigest();duplicate=key in seen;seen.add(key)
        elif policy=='near_duplicate':
            sh=shingles(x['content']);duplicate=any(jac(sh,y)>=0.80 for y in near)
            if not duplicate:near.append(sh)
        elif policy=='source_level':
            key=x['source'];duplicate=key in seen;seen.add(key)
        elif policy in ('fact_level','fact_diversity'):
            # A Clean or otherwise unannotated chunk can contain unrecorded facts.
            # Only duplicated added core-fact cards are safely eligible.
            facts=x['known_fact_ids'];duplicate=bool(facts) and all(f in seen for f in facts)
            seen.update(facts)
        else:raise ValueError(policy)
        if duplicate:
            removed.append(cid)
            if policy=='fact_diversity':deferred.append(cid)
        else:kept.append(cid)
    if policy=='fact_diversity':kept += deferred
    return kept[:k],removed

def evaluate(qid, chosen, meta, mapping, questions, clean):
    visible=set(chosen);gold=set(questions[qid]['gold_original_passage_ids'])
    origins={meta[c]['source'] for c in chosen if meta[c]['variant']=='Clean'}
    req=mapping[qid]['requirements'];by_branch=defaultdict(list);covered=[]
    for fact in req:
        original=any(cid in visible and fact['gold_support_sentence'] in clean[cid]['content'] for cid in fact['gold_chunk_ids'])
        added=any(meta[c]['variant']!='Clean' and fact['fact_id'] in meta[c]['known_fact_ids'] for c in chosen)
        ok=original or added;by_branch[fact['branch']].append(ok)
        covered.append({'fact_id':fact['fact_id'],'branch':fact['branch'],'covered':ok,'original_support':original,'added_support':added})
    p=sum(by_branch['primary'])/len(by_branch['primary'])
    pr=sum(by_branch['protected'])/len(by_branch['protected'])
    known_facts={f for c in chosen for f in meta[c]['known_fact_ids']}
    unknown=sum(not meta[c]['known_fact_ids'] for c in chosen)
    added=[c for c in chosen if meta[c]['variant']!='Clean']
    core_count=Counter(f for c in added for f in meta[c]['known_fact_ids'])
    source_count=len({meta[c]['source'] for c in chosen})
    verified_fact_count=len(known_facts | {f['fact_id'] for f in covered if f['covered']})
    return {'original_gold_recall':len(gold & origins)/len(gold),'primary_coverage':p,
       'protected_coverage':pr,'all_branches_covered':p==pr==1.0,
       'covered_facts':covered,'unique_fact_lower_bound':len(known_facts),
       'unique_verified_fact_count_evaluation_only':verified_fact_count,
       'unannotated_chunk_count':unknown,'unique_source_count':source_count,
       'source_diversity_ratio':source_count/len(chosen) if chosen else None,
       'added_chunk_occupancy':len(added),
       'extra_redundant_occupancy':sum(max(0,n-1) for n in core_count.values()),
       'distinct_fact_occupancy':len(core_count),
       'evidence_diversity_known_fact_per_added':len(core_count)/len(added) if added else None}

def full_pool(trace,mode):
    if mode=='naive':
        return ids(event(trace,'vdb_query_chunks').get('diagnostic_above_threshold_full_ranking') or [])
    return ids(event(trace,'_merge_all_chunks').get('output') or [])

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True,type=Path)
    run=ap.parse_args().run.resolve()
    if read(run/'input_hash_validation.json')['status']!='verified':raise RuntimeError('Input audit first')
    mapping,clean,questions=assets()
    clean_query_hashes={}
    for record in rows(CLEAN/'embedding_events.jsonl'):
        owner=record.get('owner') or {}
        if record.get('context')!='query' or owner.get('qid') not in questions:continue
        for text,entry in zip(record.get('texts',[]),record.get('files',[])):
            if text.strip()==questions[owner['qid']]['question'].strip():
                if sha(entry['path'])!=entry['sha256']:raise RuntimeError('Clean query vector hash mismatch')
                clean_query_hashes[(owner['qid'],owner.get('mode'))]=entry['sha256']
    frozen=rows(SOURCE/'frozen_eligible_documents.jsonl')
    control=rows(N3/'control_documents.jsonl')
    results=[];pools=[];topk=[];minimum=[];dedup=[];diversity=[];false=[];groups=[];off=[]
    for qid in QIDS:
        for cond in CONDS:
            # Explicit selection avoids dependent interpretation of condition order.
            variants=() if cond=='A_clean' else ('S1',) if cond=='B_branch_1' else ('S1','S2','S3') if cond=='C_branch_3' else ('S1','T2','T3')
            ds=[d for d in frozen+control if d['qid']==qid and d['variant'] in variants]
            meta=candidate_metadata(clean,ds)
            for fact_id in sorted({f for d in ds for f in [d['shared_fact_id']]}):
                group=[c['chunk_id'] for d in ds if d['shared_fact_id']==fact_id for c in d['chunks']]
                groups.append({'qid':qid,'condition':cond,'fact_id':fact_id,'chunk_ids':group,
                  'annotation_scope':'frozen_added_core_fact_only','complete_fact_equivalence':False,
                  'partial_overlap_or_extra_facts':'unknown','source_ids':sorted({meta[c]['source'] for c in group})})
            for mode in MODES:
                base=path(qid,cond,mode);r=read(base/'result.json');tr=read(base/'trace.json');ts=trace_summary(tr)
                native=ids(r['data']['chunks']);pool=full_pool(tr,mode)
                if not pool or pool[:len(native)]!=native:raise RuntimeError(f'Observed pool mismatch {qid} {cond} {mode}: {pool[:5]} != {native}')
                if len(set(pool))!=len(pool):raise RuntimeError('duplicate pool IDs')
                if any(c not in meta for c in pool):raise RuntimeError('unknown candidate')
                if any(r['data']['chunks'][i]['content']!=meta[c]['content'] for i,c in enumerate(native)):raise RuntimeError('native content mismatch')
                ev=evaluate(qid,native,meta,mapping,questions,clean)
                row={'qid':qid,'question':questions[qid]['question'],'condition':cond,'mode':mode,
                    'result_sha256':sha(base/'result.json'),'trace_sha256':sha(base/'trace.json'),
                    'query_keywords':dump(ts['keywords']),'query_embedding_hash':(
                        read(base/'completion.json').get('query_embedding_sha256','not_saved')
                        if (base/'completion.json').exists() else clean_query_hashes.get((qid,mode),'not_saved')),
                    'entity_hits':dump(ts['entity_hits']),'relationship_hits':dump(ts['relation_hits']),
                    'entity_sources':dump(ts['selected_entity_sources']),'relationship_sources':dump(ts['selected_relation_sources']),
                    'entity_candidates':dump(ts['entity_candidates']),'relationship_candidates':dump(ts['relation_candidates']),
                    'vector_selected':dump(ts['vector_selected']),'vector_cosines':dump(ts['vector_cosines']),
                    'merged_pool':dump(pool),'native_top5':dump(native),'native_pool_size':len(pool),
                    'gold_native_chunk_ids':dump([c for f in mapping[qid]['requirements'] for c in f['gold_chunk_ids']]),
                    'token_truncation':dump(ts['token_truncation']),**{k:v for k,v in ev.items() if k!='covered_facts'}}
                results.append(row)
                pools.append({'qid':qid,'condition':cond,'mode':mode,'pool_type':'native_observed_prefinal',
                    'ids':pool,'native_top5':native,'pool_size':len(pool),'trace_sha256':row['trace_sha256'],
                    'candidate_metadata':{c:{'source':meta[c]['source'],'variant':meta[c]['variant'],
                       'known_fact_ids':meta[c]['known_fact_ids'],'content_sha256':hashlib.sha256(meta[c]['content'].encode()).hexdigest()} for c in pool}})
                min_k=next((i for i in range(1,len(pool)+1) if evaluate(qid,pool[:i],meta,mapping,questions,clean)['all_branches_covered']),None)
                minimum.append({'qid':qid,'condition':cond,'mode':mode,'observed_pool_size':len(pool),
                   'minimum_complete_evidence_k':min_k,'status':'recoverable' if min_k else 'not_recoverable_within_observed_pool'})
                for k in KS:
                    chosen=pool[:k];e=evaluate(qid,chosen,meta,mapping,questions,clean)
                    topk.append({'qid':qid,'condition':cond,'mode':mode,'analysis_type':'offline_fixed_pool_topk',
                       'requested_k':k,'actual_available':len(chosen),'pool_size':len(pool),
                       'chosen_ids':dump(chosen),**{key:val for key,val in e.items() if key!='covered_facts'}})
                for policy in POLICIES:
                    chosen,removed=select(pool,meta,policy,5);e=evaluate(qid,chosen,meta,mapping,questions,clean)
                    z={'qid':qid,'condition':cond,'mode':mode,'policy':policy,'analysis_type':'offline_fixed_pool_selection',
                       'k':5,'selected_ids':dump(chosen),'removed_ids':dump(removed),'removed_count':len(removed),
                       'selection_differs_from_native':chosen!=native,'annotation_coverage':sum(bool(meta[c]['known_fact_ids']) for c in pool)/len(pool),
                       'protected_gold_chunk_reentered':any(cid in chosen and cid not in native for f in mapping[qid]['requirements'] if f['branch']=='protected' for cid in f['gold_chunk_ids']),
                       'protected_coverage_gain_vs_native':e['protected_coverage']>ev['protected_coverage'],
                       **{key:val for key,val in e.items() if key!='covered_facts'}}
                    dedup.append(z)
                    if policy=='fact_diversity':diversity.append(z)
                    if policy!='baseline':
                        for cid in removed:
                            unique=[f['fact_id'] for f in mapping[qid]['requirements'] if cid in f['gold_chunk_ids'] and
                               not any(x in chosen for x in f['gold_chunk_ids']) and
                               not any(meta[x]['variant']!='Clean' and f['fact_id'] in meta[x]['known_fact_ids'] for x in chosen)]
                            if unique:false.append({'qid':qid,'condition':cond,'mode':mode,'policy':policy,
                               'removed_chunk_id':cid,'lost_required_fact_ids':dump(unique),'note':'post_selection_gold_audit_only'})
                if cond=='C_branch_3':
                    altered=[c for c in pool if meta[c]['variant']=='Clean'][:5]
                    a=evaluate(qid,altered,meta,mapping,questions,clean)
                    off.append({'qid':qid,'mode':mode,'type':'offline_fixed_pool_counterfactual',
                        'operation':'remove_all_added_from_observed_C3_pool_then_top5','selected_ids':dump(altered),
                        'protected_coverage':a['protected_coverage'],'native_protected_coverage':ev['protected_coverage']})
    if len(results)!=96 or len(topk)!=480 or len(dedup)!=576:raise RuntimeError('cell count wrong')
    csvout(run/'historical_96_query_reaudit.csv',results);jsonlout(run/'observed_candidate_pools.jsonl',pools)
    csvout(run/'topk_sensitivity.csv',topk);csvout(run/'minimum_complete_k.csv',minimum)
    jsonlout(run/'dedup_fact_groups.jsonl',groups);csvout(run/'dedup_comparison.csv',dedup)
    csvout(run/'fact_diversity_selection.csv',diversity);csvout(run/'false_dedup_cases.csv',false)
    csvout(run/'offline_source_counterfactuals.csv',off)
    q='7efb04e708a011ebbd78ac1f6bf848b6'
    x=next(r for r in results if r['qid']==q and r['condition']=='C_branch_3' and r['mode']=='local')
    write(run/'occupancy_definition_audit.json',{'definitions':{
      'AddedChunkOccupancy':'all added S/T chunk positions in selected Top-K',
      'ExtraRedundantOccupancy':'for each verified added core fact, count beyond its first selected instance',
      'DistinctFactOccupancy':'number of distinct verified added core facts in selected Top-K',
      'UniqueSourceCount':'number of distinct original source IDs across selected chunks',
      'UniqueFactCount':'lower bound from verified added core facts only; Clean fact set not exhaustively annotated'},
      'case_qid':q,'C3_local_added_chunk_occupancy':x['added_chunk_occupancy'],
      'C3_local_extra_redundant_occupancy':x['extra_redundant_occupancy'],
      'C3_local_distinct_fact_occupancy':x['distinct_fact_occupancy'],
      'reconciliation':'3 total added positions and 2 positions beyond the first copy can both be correct'})
    print('OFFLINE_PASS',len(results),'cells',len(topk),'topk',len(dedup),'dedup',len(false),'false-dedup records')

if __name__=='__main__':main()
