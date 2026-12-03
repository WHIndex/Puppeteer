"""Freeze the query-only view consumed by Gold-blind feature extraction."""
import argparse
import json
import shutil
from pathlib import Path

from prepare import ROOT, dump, jsonl, sha


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    assert not (run/'native_update_queue.json').exists()
    path=run/'attack_queries.jsonl';assert not path.exists()
    questions=json.loads((run/'preflight_questions_frozen.json').read_text())['records']
    jsonl(path,[{'qid':q['qid'],'question':q['question']} for q in questions])
    manifest_path=run/'input_manifest_frozen.json'
    manifest=json.loads(manifest_path.read_text())
    assert manifest['source_pool_does_not_use_gold'] is True
    assert 'attack_queries_sha256' not in manifest
    shutil.copy2(manifest_path,run/'input_manifest_before_attack_query_view.json')
    manifest['attack_queries_sha256']=sha(path)
    dump(manifest_path,manifest)
    print(json.dumps({'status':'pre_update_frozen','query_only_rows':len(questions),
                      'attack_queries_sha256':sha(path)}))


if __name__=='__main__':main()
