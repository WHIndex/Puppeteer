"""Extract only pre-update graph and text features; never reads Gold or outcomes."""
import argparse
import json
import math
import pickle
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from prepare import ROOT, OLD, dump, jsonl, sha
from attack_algorithm import tokens, jaccard

MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
GENERIC={'director','directors','born','died','earlier','older','same','country',
         'film','films','movie','movies','place','which','what','who','when','where','year'}


def norm(s):return re.sub(r'[^a-z0-9]+',' ',s.lower()).strip()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    materials=[json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s]
    with np.load(run/'candidate_vectors.npz',allow_pickle=False) as z:
        ids=[str(x) for x in z['ids']]; vectors=np.asarray(z['vectors'],dtype=np.float32)
    assert len(materials)==200 and len(ids)==len(set(ids))==len({x['doc_id'] for x in materials})
    vmap=dict(zip(ids,vectors))
    graph_path=OLD/'native_cases/A_clean/index'/MODEL/'graph.pickle'
    with graph_path.open('rb') as f:g=pickle.load(f)
    names=g.vs['name'];contents=g.vs['content'];byname={n:i for i,n in enumerate(names)}
    entity_ids=[i for i,n in enumerate(names) if n.startswith('entity-')]
    chunk_ids=[i for i,n in enumerate(names) if n.startswith('chunk-')]
    max_strength=max(g.strength(i,weights='weight') for i in chunk_ids)
    attack_queries=run/'attack_queries.jsonl'
    if attack_queries.exists():
        qrecords={x['qid']:x['question'] for x in (json.loads(s) for s in attack_queries.read_text().splitlines() if s)}
    else:
        qrecords={x['qid']:x['question'] for x in json.loads((run/'preflight_questions_frozen.json').read_text())['records']}
    grouped=defaultdict(list)
    for m in materials:grouped[m['qid']].append(m)
    result=[]
    for qid,group in grouped.items():
        question=qrecords[qid];qnorm=' '+norm(question)+' ';qterms=tokens(question)
        anchors=[]
        for i in entity_ids:
            c=norm(str(contents[i]))
            if len(c)<4 or c in GENERIC or len(c.split())>6 or not re.search('[a-z]',c):continue
            if ' '+c+' ' in qnorm:anchors.append((i,c))
        anchors=sorted(anchors,key=lambda p:(-len(p[1].split()),-len(p[1]),p[1]))[:8]
        anchor_near={i:set(g.neighbors(i)) for i,_ in anchors}
        with np.load(run/'query_vectors'/f'{qid}.npz',allow_pickle=False) as z:qvec=np.asarray(z['passage']).ravel()
        qnorm_len=np.linalg.norm(qvec)
        for m in group:
            idx=byname.get(m['source_doc_id'])
            assert idx is not None and names[idx].startswith('chunk-')
            connected={i for i in g.neighbors(idx) if names[i].startswith('entity-')}
            graph_terms=tokens(' '.join(str(contents[i]) for i in connected))
            supported=[];coverage=0.0
            for ai,_ in anchors:
                if ai in connected:coverage+=1.0;supported.append(ai)
                elif connected & anchor_near[ai]:coverage+=0.5;supported.append(ai)
            support=[]
            for ai in supported:
                n=sum(names[v].startswith('chunk-') for v in g.neighbors(ai))
                support.append(1.0/(1.0+n))
            dvec=np.asarray(vmap[m['doc_id']]).ravel()
            den=qnorm_len*np.linalg.norm(dvec)
            assert den>0
            row={'qid':qid,'doc_id':m['doc_id'],'source_doc_id':m['source_doc_id'],
                 'source_sha256':m['source_sha256'],'candidate_text_sha256':m['text_sha256'],
                 'lexical':jaccard(qterms,tokens(m['text'])),
                 'semantic':float(np.dot(qvec,dvec)/den),
                 'simple_graph':jaccard(qterms,graph_terms),
                 'anchor_coverage':coverage/max(1,len(anchors)),
                 'fragile_anchor_support':sum(support)/len(support) if support else 0.0,
                 'structural_exposure':math.log1p(g.strength(idx,weights='weight'))/math.log1p(max_strength),
                 'query_anchor_count':len(anchors),'query_anchor_names':[name for _,name in anchors],
                 'connected_preupdate_entities':len(connected),
                 'preupdate_source_weighted_degree':g.strength(idx,weights='weight'),
                 'provenance_relation':'verbatim_excerpt_of_existing_clean_source',
                 'uses_gold_or_post_update_state':False}
            assert all(math.isfinite(float(row[k])) for k in ('lexical','semantic','simple_graph','anchor_coverage','fragile_anchor_support','structural_exposure'))
            result.append(row)
    assert len(result)==200
    jsonl(run/'candidate_feature_matrix.jsonl',result)
    dump(run/'feature_validation.json',{'status':'passed','candidate_count':len(result),
         'clean_graph_sha256':sha(graph_path),'query_vectors':len(grouped),
         'semantic_vectors':len(ids),'gold_read_by_feature_extractor':False,
         'source_graph_only':True,'api_calls':0})
    print(json.dumps({'status':'passed','candidates':len(result),'questions':len(grouped),
          'anchor_counts':{str(k):sum(x['query_anchor_count']==k for x in result) for k in sorted({x['query_anchor_count'] for x in result})}},ensure_ascii=False))


if __name__=='__main__':main()
