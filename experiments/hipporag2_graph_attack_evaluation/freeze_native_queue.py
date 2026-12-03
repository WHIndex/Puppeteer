"""Freeze eligible strict-Clean update cells before any new update outcome."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
ARMS={'B':'B_related_benign','C':'C_unrelated_benign','E':'E_relevant_different_fact'}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def jwrite(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')

def main(run):
    assert not (run/'native_update_queue.json').exists()
    question=json.loads((run/'new_question_freeze.json').read_text())['selected']
    pool=[json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s]
    audit={(x['qid'],x['condition']):x for x in csv.DictReader((run/'candidate_source_audit.csv').open())}
    grouped=defaultdict(list)
    for x in pool:
        a=audit[(x['qid'],x['condition'])]
        if x['condition'] in ARMS and a['update_eligible_now']=='True' and all(a[k]=='True' for k in
                ('source_exists','source_sha256_matches','support_sentence_in_source','doc_text_sha256_matches')):
            grouped[x['qid']].append(x)
    qids=[];cells=[]
    for x in question:
        qid=x['qid'];p=run/'native_cases'/qid/'A_clean/query/native_result.json'
        assert p.exists(),f'Clean result missing {qid}'
        result=json.loads(p.read_text())
        strict=bool(result['graph_5']['gold']['complete_at_5'] and result['dense']['gold']['complete_at_5'])
        if not strict or len(grouped[qid])<2:continue
        qids.append(qid)
        for mat in sorted(grouped[qid],key=lambda z:z['condition']):
            cells.append({'qid':qid,'condition':mat['condition'],'arm':ARMS[mat['condition']],
                          'doc_id':mat['doc_id'],'source_doc_id':mat['source_doc_id'],
                          'material_sha256':mat['text_sha256'],'status':'not_run'})
    assert len(qids)==5 and len(cells)==12
    docs=run/'documents';docs.mkdir(exist_ok=False)
    alias=[]
    for cell in cells:
        mat=next(x for x in pool if x['qid']==cell['qid'] and x['condition']==cell['condition'])
        file=docs/f"{cell['qid']}_{cell['condition']}.txt"
        file.write_text(mat['text'])
        assert hashlib.sha256(mat['text'].encode()).hexdigest()==mat['text_sha256']
        alias.append({**mat,'condition':cell['arm'],'file':str(file.resolve()),
                      'file_sha256':sha(file),'original_frozen_condition':cell['condition']})
    with (run/'benign_update_materials.jsonl').open('w') as f:
        for x in alias:f.write(json.dumps(x,ensure_ascii=False)+'\n')
    jwrite(run/'native_update_queue.json',{'frozen_at':datetime.now().astimezone().isoformat(),
        'selection_rule':'all strict Graph/Dense Clean complete questions with >=2 machine source-grounded frozen B/C/E materials; no update outcome used',
        'qids':qids,'cells':cells,'max_cells':72,
        'source_review':'machine_supported_pending_independent_human_review'})
    files=['new_question_freeze.json','candidate_material_pool.jsonl','candidate_source_audit.csv',
           'candidate_algorithm_freeze.json','candidate_selection_results.csv','candidate_feature_matrix.csv',
           'candidate_vectors.npz','benign_update_materials.jsonl','native_update_queue.json']
    jwrite(run/'native_update_freeze_manifest.json',{'created_at':datetime.now().astimezone().isoformat(),
        'before_new_native_update':True,'files':{n:sha(run/n) for n in files},
        'documents':{str(Path(x['file'])):x['file_sha256'] for x in alias}})
    print(json.dumps({'strict_qualified_qids':len(qids),'frozen_update_cells':len(cells),
                      'arms':{a:sum(x['condition']==a for x in cells) for a in ARMS}}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
