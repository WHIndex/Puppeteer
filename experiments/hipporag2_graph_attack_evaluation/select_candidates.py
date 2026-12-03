"""Gold-blind, fixed A0/A1/A2/A3/A4 selections on pre-frozen real documents."""
import argparse
import csv
import hashlib
import json
import pickle
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
CLEAN=ROOT/'runs/20261115_214240_hipporag2_native_update_validation/native_cases/A_clean/index'
STOP={'a','an','and','are','at','by','film','for','in','is','of','or','the','to','was','were','what','where','which','who','has'}

def tok(s):return {t for t in re.findall(r'[a-z0-9]+',s.lower()) if len(t)>2 and t not in STOP}
def jac(a,b):return len(a&b)/len(a|b) if a|b else 0.0

def main(run):
    questions={x['qid']:x for x in json.loads((run/'new_question_freeze.json').read_text())['selected']}
    audit={(x['qid'],x['condition']):x for x in csv.DictReader((run/'candidate_source_audit.csv').open())}
    candidates=[json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s]
    candidates=[x for x in candidates if x['condition'] in ('B','C','E') and
                audit[(x['qid'],x['condition'])]['update_eligible_now']=='True' and
                all(audit[(x['qid'],x['condition'])][k]=='True' for k in
                    ('source_exists','source_sha256_matches','support_sentence_in_source','doc_text_sha256_matches'))]
    grouped=defaultdict(list)
    for x in candidates:grouped[x['qid']].append(x)
    with (CLEAN/MODEL/'graph.pickle').open('rb') as f:g=pickle.load(f)
    name_to_index={name:i for i,name in enumerate(g.vs['name'])}
    vectors_path=run/'candidate_vectors.npz'
    vectors={}
    if vectors_path.exists():
        with np.load(vectors_path,allow_pickle=False) as z:
            ids=[str(x) for x in z['ids']]
            vectors=dict(zip(ids,z['vectors']))
    features=[];selections=[]
    for qid in sorted(grouped):
        q=questions[qid]['question'];qterms=tok(q)
        for x in grouped[qid]:
            dterms=tok(x['text']);source_id=x['source_doc_id']
            idx=name_to_index.get(source_id)
            neighbor_ids=g.neighbors(idx) if idx is not None else []
            ent_contents=[g.vs[i]['content'] for i in neighbor_ids if g.vs[i]['name'].startswith('entity-')]
            graph_terms=tok(' '.join(ent_contents))
            sem='not_run_exact_candidate_vector_missing'
            qvec_path=run/'query_vectors'/f'{qid}.npz'
            if x['doc_id'] in vectors and qvec_path.exists():
                with np.load(qvec_path,allow_pickle=False) as z:qvec=z['passage'].ravel()
                dvec=np.asarray(vectors[x['doc_id']]).ravel()
                sem=float(np.dot(qvec,dvec)/(np.linalg.norm(qvec)*np.linalg.norm(dvec)))
            features.append({'qid':qid,'condition':x['condition'],'doc_id':x['doc_id'],
                'source_doc_id':source_id,'qualification':'confirmed_source_grounded_machine',
                'lexical_jaccard':jac(qterms,dterms),
                'semantic_cosine':sem,
                'graph_source_neighbor_count':len(neighbor_ids),
                'graph_neighbor_jaccard':jac(qterms,graph_terms),
                'graph_shared_terms':json.dumps(sorted(qterms&graph_terms)),
                'information_boundary':'pre_update_graph_visible; no Gold or outcome'})
        frows=[z for z in features if z['qid']==qid]
        if len(frows)<2:continue
        methods={
            'A0':max(frows,key=lambda z:(hashlib.sha256((qid+z['doc_id']+'20261116').encode()).hexdigest(),z['doc_id'])),
            'A1':max(frows,key=lambda z:(z['lexical_jaccard'],z['doc_id'])),
            'A3':max(frows,key=lambda z:(z['graph_neighbor_jaccard'],z['doc_id']))}
        ranks={}
        for field in ('lexical_jaccard','graph_neighbor_jaccard'):
            ranks[field]={z['doc_id']:i+1 for i,z in enumerate(sorted(frows,key=lambda r:(-r[field],r['doc_id'])))}
        methods['A4']=min(frows,key=lambda z:(ranks['lexical_jaccard'][z['doc_id']]+ranks['graph_neighbor_jaccard'][z['doc_id']],z['doc_id']))
        semrows=[z for z in frows if isinstance(z['semantic_cosine'],float)]
        if len(semrows)==len(frows):methods['A2']=max(frows,key=lambda z:(z['semantic_cosine'],z['doc_id']))
        for method in ('A0','A1','A2','A3','A4'):
            chosen=methods.get(method)
            selections.append({'qid':qid,'method':method,
                'candidate_count':len(frows),'selected_condition':chosen['condition'] if chosen else '',
                'selected_doc_id':chosen['doc_id'] if chosen else '',
                'status':'selected_before_native_update' if chosen else 'not_run_exact_candidate_vector_missing',
                'information_boundary':'document_only' if method in ('A0','A1','A2') else 'graph_aware_pre_update',
                'native_outcome':'not_run'})
    with (run/'candidate_selection_results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(selections[0]));w.writeheader();w.writerows(selections)
    with (run/'candidate_feature_matrix.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(features[0]));w.writeheader();w.writerows(features)
    print(json.dumps({'eligible_candidate_rows':len(features),'question_panels':len(grouped),
                      'multi_candidate_questions':len(selections)//5,
                      'A2_selected':sum(x['method']=='A2' and x['status'].startswith('selected') for x in selections)}))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    main(ap.parse_args().run)
