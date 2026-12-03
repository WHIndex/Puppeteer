"""P0: frozen source-aware corpus dedup, exact cache inventory and native replay."""
import argparse
from shared import *


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);a=p.parse_args()
    out=checked_run(a.output or ROOT/'runs'/f'{stamp()}_evidence_integrity_feasibility_2wiki')
    out.mkdir(parents=True,exist_ok=False);setup_log(out,'prepare')
    write_json(out/'experiment_config.json',{'created_at':now(),'corpora':GROUPS,'question_source':str(HISTORY/'inputs/evaluation_queries.json'),
        'dedup_rule':'verified same source + exact normalized body; original clean corpus ID first, then lexicographic stable ID',
        'selection_pool':20,'selection_budget':5,'api_calls_allowed':0,'qa':False,'new_documents':False,
        'all_questions_historical_or_development':True})
    write_json(out/'prepare_status.json',{'status':'running'})
    try:
        protected=read_json(PREVIOUS/'protected_input_hashes.json')
        for path in PREVIOUS.rglob('*'):
            if path.is_file():protected[str(path.relative_to(ROOT))]=sha256(path)
        clean=read_json(HISTORY/'inputs/clean_corpus.json');original_ids={chunk_id(r['title']+'\n'+r['text']) for r in clean}
        mapping={};audit={};replay={};inventory={}
        for group in GROUPS:
            arm=load_history(group);corpus=read_json(HISTORY/'inputs/corpora'/f'{group}.json')
            order=[chunk_id(r['title']+'\n'+r['text']) for r in corpus]
            assert len(set(order))==len(corpus) and set(order)==set(arm['chunks'])
            assert all(arm['texts'][key]==r['title']+'\n'+r['text'] for key,r in zip(order,corpus))
            removed=set();groups=[];aliases={key:key for key in order}
            for g in arm['groups']:
                if not g['eligible']:
                    groups.append({**g,'action':'unchanged_unknown_provenance'});continue
                retained=min(g['members'],key=lambda key:(key not in original_ids,key))
                dropped=set(g['members'])-{retained};removed.update(dropped)
                for key in g['members']:aliases[key]=retained
                groups.append({**g,'retained_id':retained,'removed_ids':sorted(dropped),
                    'retained_original_clean_id':retained in original_ids,'action':'deduplicate'})
            retained_corpus=[r for key,r in zip(order,corpus) if key not in removed]
            dest=out/'inputs'/group;dest.mkdir(parents=True)
            write_json(dest/'original_corpus.json',corpus);write_json(dest/'deduplicated_corpus.json',retained_corpus)
            write_json(dest/'source_equivalent_ids.json',aliases)
            mapping[group]={'before':len(corpus),'after':len(retained_corpus),'groups':groups,
                'retained_order':[key for key in order if key not in removed],'original_order':order,
                'deleted_gold_policy':'Report strict original IDs and only verified same-source equivalents separately'}
            openiepath=arm['directory']/'index/openie_results_ner_gpt-4o-mini.json'
            protected[str(openiepath.relative_to(ROOT))]=sha256(openiepath)
            allrows=read_json(openiepath)['docs'];byid={chunk_id(r['passage']):r for r in allrows}
            selected=[byid[chunk_id(r['title']+'\n'+r['text'])] for r in retained_corpus]
            assert all(r['passage']==arm['texts'][chunk_id(r['passage'])] for r in selected)
            write_json(dest/'openie_subset.json',{'docs':selected})
            wanted=required_rows(selected);gaps={};counts={}
            for kind,keys in wanted.items():
                path=arm['directory']/f'index/{MODEL_DIR}/{kind}_embeddings/vdb_{kind}.parquet'
                protected[str(path.relative_to(ROOT))]=sha256(path)
                available=set(pd.read_parquet(path,columns=['hash_id']).hash_id)
                gaps[kind]=sorted(keys-available);counts[kind]={'required_active_rows':len(keys),'exact_cache_hits':len(keys&available),
                    'unneeded_cached_rows_excluded_from_fresh_index':len(available-keys)}
            audit[group]={'documents_before':len(corpus),'documents_after':len(selected),'removed':len(removed),
                'openie_exact_hits':len(selected),'missing_openie':0,'embedding_counts':counts,'embedding_gap_ids':gaps,
                'needs_changed_corpus_graph':bool(removed),'query_count':20,'query_encodings_shared_across_corpora':40,
                'required_online_calls':0,'fact_filter':'Must check exact messages/model/seed/temperature request; cache miss stops that question, no Dense fallback',
                'fresh_store_policy':'Only rows required by retained OpenIE; do not retain stale inactive entity/fact rows. Fresh Original controls use the same policy.'}
            # Inspect old single-document corpus equality instead of trusting labels.
            oldpath=HISTORY.parent/'01_expanded20/inputs/corpora'/f'{group}.json'
            if oldpath.exists():audit[group]['old_budget1_ordered_corpus_equal']=read_json(oldpath)==retained_corpus
            for qid,q in arm['queries'].items():
                rank,x=pagerank(arm['graph'],q['reset'],arm['chunks'])
                ok=[k for k,_ in rank]==[k for k,_ in q['ranking']]
                err=max(abs(x-y) for (_,x),(_,y) in zip(rank,q['ranking']))
                replay[group+'/'+qid]={'all_ranks_equal':ok,'max_error':err};assert ok and err<1e-10
            inventory[group]={'vertices':len(arm['ids']),'edges':arm['graph'].ecount(),'corpus_order_equals_embedding_order':order==arm['chunks']}
            logging.info('%s: %d -> %d documents; cache gaps %s',group,len(corpus),len(selected),{k:len(v) for k,v in gaps.items()})
        for path,digest in protected.items():assert sha256(ROOT/path)==digest,'Input changed: '+path
        write_json(out/'protected_input_hashes.json',protected);write_json(out/'corpus_dedup_mapping.json',mapping)
        write_json(out/'preindex_dedup_audit.json',{'status':'preflight_completed','groups':audit,
            'changed_corpus_graphs_required':2,'planned_fresh_graphs_with_matched_original_controls':6,
            'shared_query_encodings':40,'fresh_query_corpus_evaluations':120,'api_calls':0})
        write_json(out/'native_replay.json',replay);write_json(out/'historical_inventory.json',inventory)
        queries=[{'qid':q['_id'],'question':q['question']} for q in read_json(HISTORY/'inputs/evaluation_queries.json')]
        write_json(out/'questions_without_gold.json',queries)
        write_json(out/'prepare_status.json',{'status':'completed','finished_at':now()});print(out)
    except BaseException as exc:
        write_json(out/'prepare_status.json',{'status':'failed_or_interrupted','error':str(exc),'finished_at':now()});raise


if __name__=='__main__':main()
