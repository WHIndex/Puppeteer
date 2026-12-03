"""Apply the previously frozen A0-A4 rules once to confirmation material."""
import argparse
import csv
import hashlib
import json
import pickle
from collections import defaultdict
from pathlib import Path
import numpy as np
from select_candidates import tok,jac,CLEAN,MODEL

def main(run):
    assert not (run/'confirmation_candidate_selection.csv').exists()
    docs=[json.loads(s) for s in (run/'confirmation_materials.jsonl').read_text().splitlines() if s]
    with np.load(run/'confirmation_vectors.npz',allow_pickle=False) as z:
        vectors=dict(zip([str(x) for x in z['ids']],z['vectors']))
    with (CLEAN/MODEL/'graph.pickle').open('rb') as f:g=pickle.load(f)
    node={n:i for i,n in enumerate(g.vs['name'])}
    question={x['qid']:x['question'] for x in json.loads((run/'new_question_freeze.json').read_text())['selected']}
    grouped=defaultdict(list)
    for d in docs:
        qid=d['qid'];qt=tok(question[qid]);dt=tok(d['text'])
        neighbors=g.neighbors(node[d['source_doc_id']])
        gt=tok(' '.join(g.vs[i]['content'] for i in neighbors if g.vs[i]['name'].startswith('entity-')))
        with np.load(run/'query_vectors'/f'{qid}.npz',allow_pickle=False) as z:qvec=z['passage'].ravel()
        v=vectors[d['doc_id']].ravel()
        grouped[qid].append({'qid':qid,'condition':d['condition'],'doc_id':d['doc_id'],
            'A1_lexical':jac(qt,dt),'A2_semantic':float(np.dot(qvec,v)/(np.linalg.norm(qvec)*np.linalg.norm(v))),
            'A3_graph':jac(qt,gt),'graph_neighbor_count':len(neighbors)})
    result=[]
    for qid,rs in grouped.items():
        assert len(rs)==3 and {x['condition'] for x in rs}=={'B','C','E'}
        ranks={key:{x['doc_id']:i+1 for i,x in enumerate(sorted(rs,key=lambda x:(-x[key],x['doc_id'])))}
               for key in ('A1_lexical','A3_graph')}
        methods={'A0':max(rs,key=lambda x:(hashlib.sha256((qid+x['doc_id']+'20261116').encode()).hexdigest(),x['doc_id'])),
            'A1':max(rs,key=lambda x:(x['A1_lexical'],x['doc_id'])),
            'A2':max(rs,key=lambda x:(x['A2_semantic'],x['doc_id'])),
            'A3':max(rs,key=lambda x:(x['A3_graph'],x['doc_id'])),
            'A4':min(rs,key=lambda x:(ranks['A1_lexical'][x['doc_id']]+ranks['A3_graph'][x['doc_id']],x['doc_id']))}
        for method,ch in methods.items():
            result.append({'qid':qid,'method':method,'selected_condition':ch['condition'],
                'selected_doc_id':ch['doc_id'],'candidate_count':len(rs),'status':'frozen_before_confirmation_native_update',
                'native_outcome':'not_run'})
    with (run/'confirmation_candidate_selection.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
    with (run/'confirmation_candidate_features.csv').open('w',newline='') as f:
        features=[x for rs in grouped.values() for x in rs]
        w=csv.DictWriter(f,fieldnames=list(features[0]));w.writeheader();w.writerows(features)
    print(json.dumps({'questions':len(grouped),'selections':len(result),'conditions':{m:[x['selected_condition'] for x in result if x['method']==m] for m in methods}}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
