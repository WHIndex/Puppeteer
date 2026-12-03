"""Copy hash-verified Clean-only native traces into a new isolated run."""
import argparse
import json
import shutil
from pathlib import Path

from prepare import ROOT, dump, now, sha


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve();assert run.parent==ROOT/'runs'
    pilot=Path(json.loads((run/'pilot_exclusion_manifest.json').read_text())['pilot_run'])
    records=json.loads((run/'preflight_questions_frozen.json').read_text())['records']
    assert len(records)==40
    assert (run/'native_cases').is_symlink()
    (run/'query_vectors').mkdir()
    hashes=[]
    for q in records:
        qid=q['qid'];source=pilot/'native_cases'/qid/'A_clean/query'
        target=run/'native_cases'/qid/'A_clean/query'
        assert json.loads((source/'status.json').read_text())['status']=='completed_valid'
        assert not target.exists()
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(source,target)
        for name in ('status.json','query_vector_validation.json','native_trace.json','native_result.json','output_hashes.json'):
            a=source/name;b=target/name
            assert a.is_file() and b.is_file() and sha(a)==sha(b)
            hashes.append({'qid':qid,'type':'Clean_native_'+name,'source':str(a.resolve()),
                           'destination':str(b.resolve()),'sha256':sha(b)})
        a=pilot/'query_vectors'/f'{qid}.npz';b=run/'query_vectors'/f'{qid}.npz'
        shutil.copy2(a,b);assert sha(a)==sha(b)
        hashes.append({'qid':qid,'type':'query_embedding','source':str(a.resolve()),
                       'destination':str(b.resolve()),'sha256':sha(b)})
    dump(run/'clean_reuse_manifest.json',{'at':now(),'status':'hash_verified_copy',
         'pilot_clean_only_preflight_qids':len(records),'files':hashes,
         'v1_updated_results_copied':False,'api_calls':0,'core_index_modified':False})
    print(json.dumps({'status':'hash_verified_copy','qids':len(records),'files':len(hashes)},ensure_ascii=False))


if __name__=='__main__':main()
