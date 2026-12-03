"""Archive current runnable code and document known within-run observer revisions."""
import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    dest=run/'executed_code_archive'
    assert not dest.exists()
    dest.mkdir()
    files=['audit_and_freeze.py','budget.py','native_index_runner.py','query_existing.py',
        'run_discovery.py','archive_batched_queries.py','recover_cosine.py','analyze_case.py',
        'run_diagnostics.py','evaluate_reader.py','report.py','capture_code_manifest.py']
    rows=[]
    for name in files:
        src=HERE/name;target=dest/name
        shutil.copy2(src,target)
        rows.append({'file':name,'sha256':sha(target),'source_mtime':datetime.fromtimestamp(src.stat().st_mtime,ZoneInfo('Asia/Shanghai')).isoformat()})
    manifest={'captured_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'frozen_original_core':'See prior run source_commit_manifest.json; source hashes verified in this run validation.json.',
        'archived_files':rows,
        'execution_variants':[
            {'period':'initial invalid diagnostic, before 2026-11-15 15:23:12 Asia/Shanghai',
             'status':'excluded','difference':'Budget SQL did not coalesce empty in-flight sum; OpenIE caught resulting TypeError and produced empty triples. Three condition directories were renamed *_invalid_pre_api_bug and preserved. No API attempts.'},
            {'period':'valid conditions before 2026-11-15 15:34:54 Asia/Shanghai',
             'difference':'Runner used the same indexing/retrieval math but had not yet persisted query_vectors.npz and query_new_doc_cosine. Exact vectors are recovered only if hashes match.'},
            {'period':'first clean/shared-unrelated queries before 2026-11-15 15:35:31 Asia/Shanghai',
             'difference':'Queries were encoded in batches. Traces are archived as *_batch6_diagnostic or *_batch5_diagnostic and replaced in analysis by single-query replay from the same native index.'},
            {'period':'valid API events before 2026-11-15 15:47:xx Asia/Shanghai',
             'difference':'model_call_events.model_actual was a placeholder on cache hits; authoritative actual model is the attempts table. Later events record null for cache-hit model and actual returned model for HTTP attempts.'}],
        'core_index_retrieval_math_changed_during_valid_run':False,
        'all_variants_have_raw_logs':True,
        'user_credentials_copied':False}
    (run/'executed_code_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print('CODE_ARCHIVED',len(rows),flush=True)


if __name__=='__main__':main()
