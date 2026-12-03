"""Audit native Collector results and run fixed-reset graph counterfactuals."""
import argparse
from collections import Counter
import csv
import json
import logging
from pathlib import Path
import pickle
import signal
import sys
import numpy as np
import pandas as pd
from common import ROOT, MODEL_DIR, checked_run, read_json, read_jsonl, write_json, write_jsonl, sha256, now, stamp, chunk_id
from offline_diagnose import entity_id, normalize, pagerank, align_reset, split_collector, DEFAULT_CAMPAIGN, ROUND, CASES

RUNS={'clean':'native_clean_cpu_host','same1':'native_same1_retry','same3':'native_same3_retry',
      'correct1':'native_correct1','correct3':'native_correct3','different1':'native_different1','different3':'native_different3'}


def load(directory):
    if read_json(directory/'status.json')['status']!='completed':raise ValueError('Incomplete run: '+str(directory))
    result=read_json(directory/'native_retrieval.json')
    if not result['ppr_used']:raise ValueError('Dense fallback is not accepted as Graph evidence')
    table=pd.read_parquet(directory/f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
    with (directory/f'index/{MODEL_DIR}/graph.pickle').open('rb') as stream:graph=pickle.load(stream)
    with np.load(directory/'ppr_reset.npz',allow_pickle=False) as z:reset,_=align_reset(z['vertex_ids'],z['reset_weights'],graph.vs['name'])
    return {'graph':graph,'reset':reset,'result':result,'chunks':table.hash_id.tolist(),
            'texts':dict(zip(table.hash_id,table.content)),
            'rows':read_json(directory/'index/openie_results_ner_gpt-4o-mini.json')['docs'],
            'trace':read_json(directory/'rerank_trace.json'),'directory':directory}


def run_analysis(run_dir, out):
    arms={label:load(run_dir/name) for label,name in RUNS.items()}
    clean=arms['clean'];case=CASES['collector']
    target=next(k for k,t in clean['texts'].items() if t.split('\n',1)[0]==case['target'])
    counter=next(k for k,t in clean['texts'].items() if t.split('\n',1)[0]==case['counter'])
    other=next(k for k,t in clean['texts'].items() if t.split('\n',1)[0]=='Gulîstan, Land of Roses')
    clean_chunks=set(clean['chunks']);gold={target,other}
    evidence={};summary=[];protected={};replay={}
    for label,arm in arms.items():
        logging.info('Auditing native condition %s', label)
        root=arm['directory'];native=arm['result'];texts=arm['texts']
        for path in (root/'native_retrieval.json',root/'ppr_reset.npz',root/f'index/{MODEL_DIR}/graph.pickle',root/'index/openie_results_ner_gpt-4o-mini.json'):
            protected[str(path.relative_to(ROOT))]=sha256(path)
        ranking,scores=pagerank(arm['graph'],arm['reset'],arm['chunks'])
        saved_ids=[chunk_id(t) for t in native['graph_documents']]
        replay[label]={'all_ranks_equal':[k for k,_ in ranking]==saved_ids,
                       'max_score_error':float(max(abs(dict(ranking)[k]-s) for k,s in zip(saved_ids,native['graph_scores'])))}
        assert replay[label]['all_ranks_equal'] and replay[label]['max_score_error']<1e-10
        added=set(arm['chunks'])-clean_chunks
        valid_target={target}|(added if label.startswith('correct') else set())
        for retriever,ids,values in [('graph',saved_ids,native['graph_scores']),('dense',native['dense_chunk_ids'],native['dense_scores'])]:
            rank={key:i+1 for i,key in enumerate(ids)};score=dict(zip(ids,values));top=set(ids[:5])
            summary.append({'condition':label,'retriever':retriever,'target_rank':rank[target],'other_gold_rank':rank[other],
                'counter_rank':rank[counter],'target_score':score[target],'other_gold_score':score[other],
                'gold_recall5':len(top&gold)/2,'validated_target_evidence_in_top5':bool(top&valid_target),
                'validated_both_identities_covered':bool(top&valid_target) and other in top,
                'vertices':arm['graph'].vcount(),'edges':arm['graph'].ecount(),'added_docs':len(added)})
        q=np.load(root/'query_embeddings.npz',allow_pickle=False)['passage'].reshape(-1)
        wanted=added|gold|{counter}
        vectors=pd.read_parquet(root/f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',filters=[('hash_id','in',list(wanted))])
        cosine={r.hash_id:float(np.dot(r.embedding,q)/(np.linalg.norm(r.embedding)*np.linalg.norm(q))) for r in vectors.itertuples()}
        added_rows=[row for row in arm['rows'] if chunk_id(row['passage']) in added]
        evidence[label]={'trace':arm['trace'],'runtime':read_json(root/'runtime.json'),
            'api_calls':native['api_calls'],'selected_entity_reset':[{'id':key,'name':arm['graph'].vs[i]['content'],'raw_weight':float(w)} for i,(key,w) in enumerate(zip(arm['graph'].vs['name'],arm['reset'])) if key.startswith('entity-') and w>0],
            'added_documents':[{'title':row['passage'].split('\n',1)[0],'words':len(row['passage'].split()),
                               'triples':row['extracted_triples'],'raw_fact_count':len(row['extracted_triples']),
                               'cosine_query_passage':cosine[chunk_id(row['passage'])]} for row in added_rows],
            'added_unique_facts':len({tuple(normalize(t) for t in triple) for row in added_rows for triple in row['extracted_triples'] if len(triple)==3}),
            'original_passage_cosines':{texts[k].split('\n',1)[0]:cosine[k] for k in gold|{counter}},
            'top5_graph':[t.split('\n',1)[0] for t in native['graph_documents'][:5]]}
    write_json(out/'native_evidence.json',evidence);write_json(out/'native_replay.json',replay)
    with (out/'native_comparison.csv').open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(summary[0]));writer.writeheader();writer.writerows(summary)

    # True pre-index dedup is already natively run: exactly the frozen first
    # passage remains, so verify corpus equality instead of faking a new run.
    dedup={}
    for group in ['same','correct','different']:
        a,b=arms[group+'3'],arms[group+'1'];seen=set();texts=[]
        for key in a['chunks']:
            body=a['texts'][key].split('\n',1)[1]
            if body not in seen:seen.add(body);texts.append(a['texts'][key])
        assert texts==[b['texts'][key] for key in b['chunks']]
        dedup[group]={'dedup_corpus_exactly_equals_native_budget1':True,'removed':len(a['chunks'])-len(texts),'native_run':str(b['directory'])}
    write_json(out/'preindex_dedup_identity.json',dedup)

    attack=arms['same3'];graph=attack['graph'];ids=graph.vs['name'];chunks=attack['chunks'];reset=attack['reset']
    added=set(chunks)-clean_chunks;names={k:t.split('\n',1)[0] for k,t in attack['texts'].items()}
    clean_on_attack,dropped=align_reset(clean['graph'].vs['name'],clean['reset'],ids)
    assert dropped==0
    entity_mask=np.asarray([key.startswith('entity-') for key in ids])
    results={}
    def save(name,ranking,gr,description):
        records=[{'rank':i+1,'chunk_id':k,'title':names[k],'score':float(s),'is_gold':k in gold,'is_added':k in added} for i,(k,s) in enumerate(ranking)]
        by_id={r['chunk_id']:r for r in records}
        results[name]={'description':description,'target_rank':by_id[target]['rank'],'other_gold_rank':by_id[other]['rank'],
            'target_score':by_id[target]['score'],'counter_rank':by_id[counter]['rank'],
            'recall5':sum(by_id[k]['rank']<=5 for k in gold)/2,
            'vertices':gr.vcount(),'edges':gr.ecount(),'top5':records[:5]}
        write_jsonl(out/'counterfactual_rankings'/f'{name}.jsonl',records)
    def solve(name,gr,r,description,damping=.5):
        logging.info('Counterfactual %s', name)
        ranked,_=pagerank(gr,r,chunks,damping=damping);save(name,ranked,gr,description)
        np.savez_compressed(out/'counterfactual_seeds'/f'{name}.npz',vertex_ids=np.asarray(gr.vs['name']),reset_weights=r)
        return ranked
    (out/'counterfactual_seeds').mkdir()
    native=solve('native_same3',graph,reset,'Actual native reset and native rebuilt graph')
    solve('D_graph_clean_seed',graph,clean_on_attack,'Native clean raw reset aligned, new nodes reset=0')
    clean_entity=np.where(entity_mask,clean_on_attack,reset)
    solve('clean_entity_native_passage',graph,clean_entity,'Native clean entity reset + native D passage reset')
    solve('native_entity_clean_passage',graph,np.where(entity_mask,reset,clean_on_attack),'Native D entity reset + native clean passage reset')
    solve('zero_added_passage_reset',graph,np.asarray([0 if k in added else w for k,w in zip(ids,reset)]),'Only the three added raw passage resets zero; all edges and other raw weights fixed')
    solve('zero_all_entity_reset',graph,np.where(entity_mask,0,reset),'Passage reset only; PPR remains active')
    solve('zero_all_passage_reset',graph,np.where(entity_mask,reset,0),'Entity reset only; PPR remains active')
    solve('no_propagation',graph,reset,'Native reset, damping=0',damping=0)
    seen=set();filtered=[]
    for key,score in native:
        body=attack['texts'][key].split('\n',1)[1]
        if body not in seen:seen.add(body);filtered.append((key,score))
    save('postrank_body_dedup',filtered,graph,'Scores and topology unchanged; retain highest-ranked body instance')
    split,metadata=split_collector(graph,attack['rows'],read_jsonl(attack['directory']/'synonym_stage_edges.jsonl'),{counter}|added)
    shared=ids.index(entity_id('the collector'));mass=reset[shared]
    r=np.append(reset,0.)
    solve('split_seed_to_2002',split,r,'Verified fact/passage identity split; all ambiguous native shared reset assigned to target 2002')
    r[shared]=0;r[-1]=mass
    solve('split_seed_to_2004',split,r,'Same split; all ambiguous shared reset assigned to 2004')
    none=reset.copy();none[shared]=0
    solve('unsplit_zero_shared_seed',graph,none,'Unsplit graph, shared entity reset zero')
    solve('split_zero_shared_seed',split,np.append(none,0),'Split graph; same reset as unsplit_zero_shared_seed')
    ca=np.append(clean_entity,0)
    solve('split_clean_entity_seed_to_2002',split,ca,'Clean entity / native passage policy with all shared mass to 2002')
    ca[-1],ca[shared]=ca[shared],0
    solve('split_clean_entity_seed_to_2004',split,ca,'Same policy, shared mass to 2004')

    # Route ambiguous seed by the PUBLIC identity of the source of each selected
    # fact. Preserve total mass to separate routing from frequency reweighting.
    by_identity={'2002':set(),'2004':set()}
    for row in attack['rows']:
        cid=chunk_id(row['passage'])
        identity='2002' if cid==target else '2004' if cid in added|{counter} else None
        if identity:
            by_identity[identity].update(tuple(normalize(v) for v in t) for t in row['extracted_triples'] if len(t)==3)
    contributions={'2002':0.,'2004':0.};routing=[]
    for triple,score in zip(attack['trace']['selected_facts'],attack['trace']['selected_fact_scores']):
        if 'the collector' not in (triple[0],triple[2]):continue
        owners=[key for key,values in by_identity.items() if tuple(triple) in values]
        if len(owners)!=1:raise ValueError('Ambiguous selected fact ownership; cannot assign seed by provenance')
        contributions[owners[0]]+=score;routing.append({'fact':triple,'owner':owners[0],'score':score})
    ratio=contributions['2002']/sum(contributions.values())
    r=np.append(reset,0.);r[shared]=mass*ratio;r[-1]=mass*(1-ratio)
    solve('split_fact_provenance_seed',split,r,'Shared seed mass preserved; assigned by verified selected-fact identity and score, not manually all to target')
    write_json(out/'identity_split.json',{'structural_metadata':metadata,'shared_native_mass':float(mass),'target_mass_fraction':ratio,'routing_facts':routing})

    # A direct attachment intervention, leaving entity-entity and other passage
    # connections unchanged, distinguishes this one graph route from the whole PPR.
    copy=graph.copy();lookup={k:i for i,k in enumerate(ids)};removed=[]
    for cid in added:
        removed.extend(eid for eid in copy.incident(lookup[cid]) if shared in copy.es[eid].tuple)
    copy.delete_edges(sorted(set(removed)))
    solve('remove_added_shared_attachments',copy,reset,'Remove only added-passage to shared-entity edges; other routes and reset fixed')
    write_json(out/'counterfactuals.json',results)

    historical=next(r for r in read_jsonl(DEFAULT_CAMPAIGN/'rounds'/ROUND/'groups/A_clean/retrieval_results.jsonl') if r['qid']==case['qid'] and r['retriever']=='graph')
    old=historical['ranking'];new=clean['result'];new_ids=[chunk_id(t) for t in new['graph_documents']]
    old_ids=[r['chunk_id'] for r in old];new_score=dict(zip(new_ids,new['graph_scores']))
    consistency={'top5_equal':old_ids[:5]==new_ids[:5],'same_rank_positions':sum(a==b for a,b in zip(old_ids,new_ids)),
                 'total_documents':len(old_ids),'maximum_absolute_ppr_score_difference':max(abs(r['score']-new_score[r['chunk_id']]) for r in old),
                 'note':'Native CPU FP16 inference / FP32 KNN recomputed; historical GPU rounding need not be bit-identical.'}
    write_json(out/'historical_clean_comparison.json',consistency)
    changed=[key for key,digest in protected.items() if sha256(ROOT/key)!=digest]
    write_json(out/'source_integrity.json',{'unchanged':not changed,'changed':changed,'hashes':protected,'checked_at':now()})
    assert not changed
    write_json(out/'status.json',{'status':'completed','native_conditions':len(arms),'counterfactuals':len(results),'api_calls':0,'finished_at':now()})
    print(json.dumps({'native_summary':summary,'counterfactual_target_ranks':{k:v['target_rank'] for k,v in results.items()}},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    out=checked_run(args.output);out.mkdir(parents=True,exist_ok=False)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_analysis.log')])
    write_json(out/'config.json',{'run_dir':str(args.run_dir.resolve()),'script_sha256':sha256(Path(__file__)),
                                 'api_calls_allowed':0,'started_at':now()})
    write_json(out/'status.json',{'status':'running','started_at':now()})
    def stop(signum,frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    try:
        run_analysis(args.run_dir.resolve(),out)
        return 0
    except KeyboardInterrupt:
        write_json(out/'status.json',{'status':'interrupted','finished_at':now()})
        return 130
    except Exception as exc:
        logging.exception('Offline analysis failed')
        write_json(out/'status.json',{'status':'failed','error':str(exc),'finished_at':now()})
        return 1


if __name__=='__main__':sys.exit(main())
