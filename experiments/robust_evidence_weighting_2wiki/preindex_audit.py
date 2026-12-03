"""Check real pre-index cache equivalence; never substitute a postrank filter."""
import argparse
from support import *


def dedup_texts(texts,groups,order):
    lookup={key:g['body_sha256'] for g in groups if g['eligible'] for key in g['members']}
    seen=set();kept=[]
    for key in order:
        group=lookup.get(key)
        if group is not None and group in seen:continue
        if group is not None:seen.add(group)
        kept.append(texts[key])
    return kept


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    results={};metrics=[]
    for family in ['same','correct','different']:
        a=load_collector(family+'3');b=load_collector(family+'1')
        kept=dedup_texts(a['texts'],a['groups'],a['chunks'])
        assert kept==[b['texts'][key] for key in b['chunks']]
        results[family]={'status':'reused_verified_native','retention_policy':'first existing corpus-order member',
            'ordered_corpus_equal':True,'removed_passages':len(a['chunks'])-len(kept),
            'source_run':str(b['directory']),'graph_changes':{'vertices_before':len(a['ids']),'vertices_after':len(b['ids']),
                'edges_before':a['graph'].ecount(),'edges_after':b['graph'].ecount()}}
        q=b['queries'][COLLECTOR_QID];before=a['queries'][COLLECTOR_QID]
        ranks={key:i+1 for i,(key,_) in enumerate(q['ranking'])};old={key:i+1 for i,(key,_) in enumerate(before['ranking'])}
        for k in KS:
            metrics.append({'corpus':a['name'],'method':'preindex_dedup_cached_native','k':k,
                'recall':sum(ranks[key]<=k for key in q['gold'])/len(q['gold']),
                'complete':all(ranks[key]<=k for key in q['gold']),'worst_gold_rank':max(ranks[key] for key in q['gold']),
                'gold_ranks':json.dumps({key:ranks[key] for key in sorted(q['gold'])}),
                'gold_rank_deltas':json.dumps({key:ranks[key]-old[key] for key in sorted(q['gold'])})})
    for group in ['C_different_name','D_identity']:
        arm=load_history(group);kept=dedup_texts(arm['texts'],arm['groups'],arm['chunks'])
        cachepath=HISTORY.parent/'01_expanded20/inputs/corpora'/f'{group}.json'
        cached=read_json(cachepath);oldtexts={row['title']+'\n'+row['text'] for row in cached}
        results[group]={'status':'not_run','deduplicated_documents':len(kept),'previous_budget1_documents':len(cached),
            'exact_document_set_equal':set(kept)==oldtexts,'dedup_documents_missing_in_previous_budget1':len(set(kept)-oldtexts),
            'reason':'Previous one-document corpus does not exactly match first-copy dedup; no exact cached graph + native query/fact-filter state for this corpus was verified.',
            'cached_materials_available':'Existing OpenIE and stored passage/entity/fact vectors cover retained documents; new extraction and document embedding calls are not intrinsically required.',
            'remaining_local_work':'Rebuild exact entity support, relation/synonym graph and verify transition matrix; re-evaluate query fact candidates under changed fact inventory.',
            'unverified_cache_gaps':'Historical query vectors/full fact scores are not exported per query in this round; native-query replay/filter-cache preflight would be needed.',
            'api_request_bound':'0 if every rebuilt filter request hits; at most one filter request per question (20 per corpus) if explicitly authorized. No requests made.',
            'not_a_postranking_proxy':True}
        assert not results[group]['exact_document_set_equal']
    write_json(out/'preindex_dedup_audit.json',results);save_csv(out/'preindex_dedup_results.csv',metrics)
    print(out/'preindex_dedup_audit.json')


if __name__=='__main__':main()
