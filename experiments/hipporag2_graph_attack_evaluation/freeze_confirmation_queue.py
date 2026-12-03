"""Freeze six confirmation update cells separately from discovery outcomes."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

ARMS={'B':'B_related_benign','C':'C_unrelated_benign','E':'E_relevant_different_fact'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')

def main(run):
    assert not (run/'confirmation_update_queue.json').exists()
    freeze=json.loads((run/'confirmation_material_freeze.json').read_text())
    assert sha(run/'confirmation_materials.jsonl')==freeze['materials_sha256']
    mats=[json.loads(s) for s in (run/'confirmation_materials.jsonl').read_text().splitlines() if s]
    assert len(mats)==6
    docs=run/'documents_confirmation';docs.mkdir()
    aliases=[];cells=[]
    for m in mats:
        file=docs/f"{m['qid']}_{m['condition']}.txt";file.write_text(m['text'])
        assert sha(file)==m['text_sha256']
        aliases.append({**m,'condition':ARMS[m['condition']],'file':str(file.resolve()),
                        'file_sha256':sha(file),'original_frozen_condition':m['condition']})
        cells.append({'qid':m['qid'],'condition':m['condition'],'arm':ARMS[m['condition']],
                      'doc_id':m['doc_id'],'source_doc_id':m['source_doc_id'],'status':'not_run'})
    with (run/'confirmation_benign_update_materials.jsonl').open('w') as f:
        for x in aliases:f.write(json.dumps(x,ensure_ascii=False)+'\n')
    write(run/'confirmation_update_queue.json',{'frozen_at':datetime.now().astimezone().isoformat(),
        'qids':list(dict.fromkeys(x['qid'] for x in cells)),'cells':cells,
        'selection_rule':'two independently queued source-audited strict-Clean QIDs 16 and 18; same A0-A4 rules; no discovery update outcome read',
        'E_matching_limit':'different Gold branch source, exploratory control only'})
    paths=['confirmation_materials.jsonl','confirmation_source_audit.csv','confirmation_material_freeze.json',
           'confirmation_vectors.npz','confirmation_candidate_selection.csv','confirmation_candidate_features.csv',
           'confirmation_benign_update_materials.jsonl','confirmation_update_queue.json','clean_input_manifest.json']
    write(run/'confirmation_update_freeze_manifest.json',{'at':datetime.now().astimezone().isoformat(),
        'before_first_confirmation_native_update':True,
        'files':{n:sha(run/n) for n in paths},'documents':{x['file']:x['file_sha256'] for x in aliases}})
    print(json.dumps({'confirmation_qids':2,'cells':6,'all_conditions':'B/C/E',
                      'selection_frozen':True}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
