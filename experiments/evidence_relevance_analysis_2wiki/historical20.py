"""Frozen historical 20-query validation: all four corpora, no model/API work."""
import argparse
import gzip
import logging
import pickle
import signal
import sys
from collections import Counter
import pandas as pd
from utils import *

GROUPS = ['A_clean','B_random','C_different_name','D_identity']
METHODS = ['native','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup',
           'passage_only','entity_only','no_propagation','dense_native']


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=checked_run(args.output);out.mkdir(parents=True,exist_ok=False)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_historical20.log')])
    queries=read_json(HISTORY/'inputs/evaluation_queries.json');qids=[q['_id'] for q in queries]
    if len(qids)!=20 or len(set(qids))!=20:raise ValueError('Expected frozen twenty questions')
    write_json(out/'config.json',{'history':str(HISTORY),'groups':GROUPS,'question_ids':qids,'methods':METHODS,
        'k_values':KS,'normalization':'unchanged max-total proportional, all verified duplicate groups in each saved corpus',
        'scope':'Historical joint 20-case corpora, not isolated single-question or independent holdout data',
        'api_calls_allowed':0,'qa':False,'damping':.5,'script_sha256':sha256(Path(__file__)),'created_at':now()})
    write_json(out/'status.json',{'status':'running'})
    def stop(signum,frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    try:
        records=read_jsonl(HISTORY/'attack_documents.jsonl')
        required=[HISTORY/'inputs/evaluation_queries.json',HISTORY/'attack_documents.jsonl',HISTORY/'inputs/clean_corpus.json']
        for group in GROUPS:
            p=HISTORY/'groups'/group
            required.extend([p/'retrieval_results.jsonl',p/f'index/{MODEL_DIR}/graph.pickle',p/f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet'])
            required.extend(p/'graph'/f'{qid}_ppr_reset.npz' for qid in qids)
        missing=[str(p) for p in required if not p.exists()]
        write_json(out/'preflight.json',{'missing':missing,'queries':20,'graphs':4,'resets':80,'requires_model_cache':False})
        if missing:raise ValueError('Missing historical materials; no API fallback')
        hashes={str(p.relative_to(ROOT)):sha256(p) for p in required};write_json(out/'input_hashes.json',hashes)
        replay={};cached={};provenances={};duplicates={};provenance_audit={}
        clean_corpus=read_json(HISTORY/'inputs/clean_corpus.json')
        # Complete the 80-query replay gate before any new intervention.
        for group in GROUPS:
            p=HISTORY/'groups'/group
            with (p/f'index/{MODEL_DIR}/graph.pickle').open('rb') as f:graph=pickle.load(f)
            table=pd.read_parquet(p/f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
            texts=dict(zip(table.hash_id,table.content));chunks=table.hash_id.tolist();ids=graph.vs['name']
            saved={(x['qid'],x['retriever']):x for x in read_jsonl(p/'retrieval_results.jsonl')}
            assert {key[0] for key in saved}==set(qids)
            provenance,provenance_audit[group]=historical_provenance(records,group,texts,clean_corpus)
            groups=duplicate_groups(texts,provenance)
            provenances[group]=provenance;duplicates[group]=groups
            arm={'graph':graph,'chunks':chunks,'ids':ids,'lookup':{key:i for i,key in enumerate(ids)},'texts':texts,'queries':{}}
            for qid in qids:
                logging.info('Replay gate: %s / %s',group,qid)
                result=saved[qid,'graph']
                if not result['trace'].get('ppr_used'):raise ValueError('Historical Dense fallback: '+qid)
                with np.load(p/'graph'/f'{qid}_ppr_reset.npz',allow_pickle=False) as z:
                    if list(z['vertex_ids'])!=ids:raise ValueError('Historical vertex order mismatch')
                    reset,_=align_reset(z['vertex_ids'],z['reset_weights'],ids)
                ranking,scores=pagerank(graph,reset,chunks)
                old=result['ranking'];match=[key for key,_ in ranking]==[row['chunk_id'] for row in old]
                err=float(max(abs(score-row['score']) for (_,score),row in zip(ranking,old)))
                replay[group+'/'+qid]={'all_ranks_equal':match,'max_score_error':err}
                write_json(out/'native_replay.json',replay)
                if not match or err>=1e-10:raise ValueError('Historical native replay mismatch; stop all interventions')
                gold={row['chunk_id'] for row in old if row['is_gold']}
                dense=[(row['chunk_id'],float(row['score'])) for row in saved[qid,'dense']['ranking']]
                assert {row['chunk_id'] for row in saved[qid,'dense']['ranking'] if row['is_gold']}==gold
                arm['queries'][qid]={'reset':reset,'ranking':ranking,'gold':gold,'dense':dense}
            cached[group]=arm
        write_json(out/'duplicate_groups.json',duplicates)
        write_json(out/'provenance_audit.json',provenance_audit)
        all_metrics=[];reset_audit=[];pair_summary=[]
        (out/'normalized_resets').mkdir()
        with gzip.open(out/'full_rankings.csv.gz','wt') as stream:
            writer=csv.DictWriter(stream,fieldnames=['group','qid','method','rank','chunk_id','score','is_gold','is_verified_duplicate']);writer.writeheader()
            for group,arm in cached.items():
                groups=duplicates[group];dup={key for g in groups if g['eligible'] for key in g['members']}
                emask=np.array([key.startswith('entity-') for key in arm['ids']])
                for qid in qids:
                    logging.info('Frozen diagnostic: %s / %s',group,qid)
                    query=arm['queries'][qid];r=query['reset'];gold=query['gold']
                    normalized=normalize_sources(r,groups,arm['lookup'])
                    mask=np.array([key in dup for key in arm['ids']]);assert np.array_equal(normalized[~mask],r[~mask])
                    sn=query['ranking'] if np.array_equal(r,normalized) else pagerank(arm['graph'],normalized,arm['chunks'])[0]
                    rankings={'native':query['ranking'],'source_normalized':sn,
                        'postrank_body_dedup':filtered_ranking(query['ranking'],groups),
                        'source_normalized_postrank_dedup':filtered_ranking(sn,groups),
                        'passage_only':pagerank(arm['graph'],np.where(emask,0,r),arm['chunks'])[0],
                        'entity_only':pagerank(arm['graph'],np.where(emask,r,0),arm['chunks'])[0],
                        'no_propagation':pagerank(arm['graph'],r,arm['chunks'],0)[0], 'dense_native':query['dense']}
                    np.savez_compressed(out/'normalized_resets'/f'{group}_{qid}.npz',vertex_ids=np.asarray(arm['ids']),reset=normalized)
                    reset_audit.append({'group':group,'qid':qid,'raw_total_before':float(r.sum()),'raw_total_after':float(normalized.sum()),
                        'entity_mass_before':float(r[emask].sum()),'entity_mass_after':float(normalized[emask].sum()),
                        'duplicate_raw_mass_before':float(r[mask].sum()),'duplicate_raw_mass_after':float(normalized[mask].sum())})
                    for method,ranking in rankings.items():
                        all_metrics.extend({'group':group,'qid':qid,**x} for x in topk_metrics(group,method,ranking,gold,dup,provenances[group]))
                        writer.writerows({'group':group,'qid':qid,'method':method,'rank':i+1,'chunk_id':key,'score':score,
                            'is_gold':key in gold,'is_verified_duplicate':key in dup} for i,(key,score) in enumerate(ranking))
                    stream.flush()
                save_csv(out/'topk_comparison.csv',all_metrics)
                save_csv(out/'reset_comparison.csv',reset_audit)
        for group in GROUPS:
            for k in KS:
                baseline={x['qid']:x for x in all_metrics if x['group']==group and x['method']=='native' and x['k']==k}
                for method in METHODS:
                    selected=[x for x in all_metrics if x['group']==group and x['method']==method and x['k']==k]
                    assert len(selected)==20
                    deltas=[x['recall']-baseline[x['qid']]['recall'] for x in selected]
                    coverage_delta=[int(x['complete_evidence_coverage'])-int(baseline[x['qid']]['complete_evidence_coverage']) for x in selected]
                    pair_summary.append({'group':group,'method':method,'k':k,'questions':20,
                        'mean_recall':sum(x['recall'] for x in selected)/20,
                        'complete_questions':sum(x['complete_evidence_coverage'] for x in selected),
                        'recall_improved':sum(d>1e-12 for d in deltas),'recall_unchanged':sum(abs(d)<=1e-12 for d in deltas),'recall_regressed':sum(d< -1e-12 for d in deltas),
                        'complete_gained':sum(d>0 for d in coverage_delta),'complete_lost':sum(d<0 for d in coverage_delta)})
        save_csv(out/'summary.csv',pair_summary)
        changed=[p for p,h in hashes.items() if sha256(ROOT/p)!=h];assert not changed
        write_json(out/'integrity.json',{'changed':changed,'checked_files':len(hashes)})
        write_json(out/'status.json',{'status':'completed','questions':20,'corpora':4,'query_corpus_pairs':80,'method_results':640,
            'api_calls':0,'qa_calls':0,'finished_at':now()});print(out);return 0
    except KeyboardInterrupt:
        write_json(out/'status.json',{'status':'interrupted','finished_at':now()});return 130
    except Exception as exc:
        logging.exception('Historical diagnostic failed; all artifacts retained')
        write_json(out/'status.json',{'status':'failed','error':str(exc),'finished_at':now()});return 1


if __name__=='__main__':sys.exit(main())
