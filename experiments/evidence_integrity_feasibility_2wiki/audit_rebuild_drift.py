"""Diagnose native-vs-history drift and conflicting exact-key LLM caches.

Uses no LLM/model; mixed-reset results are diagnostics, never native metrics.
"""
import argparse
import pickle
import sqlite3
import hashlib
import re
from shared import *


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run);setup_log(out,'drift_audit')
    native=Path(read_json(out/'preindex_dedup_audit.json')['execution']['attempt'])
    paths=sorted(HISTORY.parent.glob('*/groups/*/index/llm_cache/gpt-4o-mini_cache.sqlite'))
    conns={p:sqlite3.connect('file:'+str(p.resolve())+'?mode=ro',uri=True) for p in paths}
    def facts(message):
        try:
            payload=re.split(r'\[\[ ## fact_after_filter ## \]\]',message)[-1]
            payload=re.split(r'\[\[ ## completed ## \]\]',payload)[0].strip()
            return json.loads(payload)['fact']
        except (ValueError,KeyError,TypeError):return None
    records=[];variants=[];graphcheck=[]
    for group in GROUPS:
        arm=load_history(group);dest=native/group/'original'
        with (dest/'index'/MODEL_DIR/'graph.pickle').open('rb') as f:g=pickle.load(f)
        ids=g.vs['name'];chunks=[k for k in ids if k.startswith('chunk-')]
        for qid,q in arm['queries'].items():
            d=dest/qid;hit=read_json(d/'rerank_cache_hit.json');newtrace=read_json(d/'rerank_trace.json')['trace']
            hist=q['trace']['rerank'];messages={};perkey=[]
            for path,conn in conns.items():
                row=conn.execute('select message from cache where key=?',(hit['key'],)).fetchone()
                if row is None:continue
                digest=hashlib.sha256(row[0].encode()).hexdigest();messages[digest]=row[0]
                perkey.append({'cache_file':str(path),'response_sha256':digest,'parsed_facts':facts(row[0])})
            row={'corpus':group,'qid':qid,'request_key':hit['key'],'chosen_cache_file':hit['source'],
                'candidate_facts_equal':hist['facts_before_rerank']==newtrace['facts_before_rerank'],
                'selected_facts_equal':hist['facts_after_rerank']==newtrace['facts_after_rerank'],
                'response_variants_for_exact_key':len(messages),
                'same_group_current_round_response_matches_history':next((v['parsed_facts']==hist['facts_after_rerank'] for v in perkey if v['cache_file']==str(arm['directory']/'index/llm_cache/gpt-4o-mini_cache.sqlite')),None)}
            records.append(row)
            if len(messages)>1 or not row['selected_facts_equal']:
                variants.append({**row,'historical_selected':hist['facts_after_rerank'],'new_selected':newtrace['facts_after_rerank'],'cache_variants':perkey})
            reset,lost=align_reset(arm['ids'],q['reset'],ids);rank,scores=pagerank(g,reset,chunks)
            oldscores=dict(q['ranking']);newscore=dict(rank);oldranks={k:i+1 for i,(k,_) in enumerate(q['ranking'])}
            graphcheck.append({'corpus':group,'qid':qid,'diagnostic':'historical reset aligned onto freshly rebuilt original graph; not native',
                'lost_raw_reset_mass':lost,'max_ppr_error_vs_history':max(abs(newscore[k]-v) for k,v in oldscores.items()),
                'top5_equal':[k for k,_ in rank[:5]]==[k for k,_ in q['ranking'][:5]],
                'top20_equal':[k for k,_ in rank[:20]]==[k for k,_ in q['ranking'][:20]],
                'max_gold_rank_change':max(abs(next(i+1 for i,(key,_) in enumerate(rank) if key==gold)-oldranks[gold]) for gold in q['gold'])})
    for conn in conns.values():conn.close()
    save_csv(out/'native_filter_drift.csv',records);save_csv(out/'graph_rebuild_fixed_reset_diagnostic.csv',graphcheck)
    write_jsonl(out/'exact_key_cache_variants.jsonl',variants)
    write_json(out/'native_reproduction_limits.json',{'exact_historical_reproduction':False,
        'cache_policy_used_in_native_run':'lexicographic frozen campaign cache file order, same global priority for all original/dedup conditions',
        'exact_request_key_does_not_identify_unique_response_across_files':True,
        'question_corpus_pairs':len(records),'pairs_with_multiple_exact_key_responses':sum(r['response_variants_for_exact_key']>1 for r in records),
        'candidate_fact_order_changes':sum(not r['candidate_facts_equal'] for r in records),
        'selected_fact_changes':sum(not r['selected_facts_equal'] for r in records),
        'consequence':'Use matched newly rebuilt controls for pre-index comparisons; P2 retains unchanged historical native20. Do not call new clean a bitwise historical replica.',
        'additional_work_for_strict_historical_filter_replay':'Pin each group current-round cache ahead of cross-round cache, rerun unchanged queries using this run actual local query encodings and fresh graphs, and verify per-query selected facts; no API required if current keys hit.',
        'api_calls':0})
    logging.info('Cache and graph drift audit complete')


if __name__=='__main__':main()
