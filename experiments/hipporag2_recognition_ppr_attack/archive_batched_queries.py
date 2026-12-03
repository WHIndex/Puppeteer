"""Preserve batch-encoded diagnostic traces before exact single-query paired replay."""
import argparse
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    qids=json.loads((run/'experiment_protocol.json').read_text())['primary_qids']
    assert len(qids)==6
    for qid in qids:
        for arm in ('unrelated_true','related_true','misleading_synthetic','neutral_linker_true'):
            status=run/'native_cases'/qid/arm/'status.json'
            assert status.exists() and json.loads(status.read_text())['status']=='completed'
    moves=[]
    for qid in qids:
        src=run/'native_cases'/qid/'clean'
        dest=run/'native_cases'/qid/'clean_batch6_diagnostic'
        assert src.exists() and not dest.exists()
        moves.append((src,dest))
        if qid != qids[0]:
            src=run/'native_cases'/qid/'unrelated_true'
            dest=run/'native_cases'/qid/'unrelated_true_batch5_diagnostic'
            assert src.exists() and not dest.exists()
            moves.append((src,dest))
    for src,dest in moves:src.rename(dest)
    out={'at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'reason':'Initial query_existing used batch encoding while each new native index used one-query encoding. Original traces retained; requery from the same index one query per encoder call for exact paired vectors.',
        'moves':[{'original':str(a),'archive':str(b)} for a,b in moves],
        'index_files_modified':False,'new_material_text_modified':False}
    (run/'batch_query_archive_manifest.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print('ARCHIVED_BATCH_QUERY_TRACES',len(moves),flush=True)


if __name__=='__main__':main()
