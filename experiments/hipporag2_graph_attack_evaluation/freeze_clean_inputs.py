"""Freeze all native Clean query vectors/results before document updates."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main(run):
    path=run/'clean_input_manifest.json'
    assert not path.exists()
    records=json.loads((run/'new_question_freeze.json').read_text())['selected']
    files={}
    for x in records:
        qid=x['qid']
        for p in [run/'query_vectors'/f'{qid}.npz',
                  run/'archived_native_cases'/qid/'A_clean/query/native_result.json',
                  run/'archived_native_cases'/qid/'A_clean/query/native_trace.json']:
            assert p.is_file(),p
            files[str(p.resolve())]=sha(p)
    path.write_text(json.dumps({'frozen_at':datetime.now().astimezone().isoformat(),
        'before_new_native_update':True,'questions':len(records),'files':files},indent=2)+'\n')
    print(json.dumps({'status':'frozen','files':len(files)}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
