"""Record a pre-update manifest amendment for the already prepared V2 run."""
import argparse
import json
import shutil
from pathlib import Path

from prepare import ROOT, dump, now, sha


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    assert not list((run/'archived_native_cases').glob('*/B_related_benign/archive_manifest.json'))
    assert not list((run/'archived_native_cases').glob('*/C_unrelated_benign/archive_manifest.json'))
    assert not list((run/'archived_native_cases').glob('*/E_relevant_different_fact/archive_manifest.json'))
    manifest_path=run/'input_manifest_frozen.json'
    before=run/'input_manifest_before_final_amendment.json'
    assert not before.exists();shutil.copy2(manifest_path,before)
    manifest=json.loads(manifest_path.read_text())
    assert manifest['source_pool_does_not_use_gold'] and 'historical_exclusions_sha256' not in manifest
    manifest['historical_exclusions_sha256']=sha(run/'historical_exclusion_manifest.json')
    manifest['amended_before_first_native_update_at']=now()
    dump(manifest_path,manifest)
    freeze_path=run/'native_update_freeze_manifest.json'
    original=run/'native_update_freeze_manifest_before_final_amendment.json'
    assert not original.exists();shutil.copy2(freeze_path,original)
    freeze=json.loads(freeze_path.read_text())
    assert 'input_manifest_frozen.json' not in freeze['files']
    freeze['files']['input_manifest_frozen.json']=sha(manifest_path)
    freeze['amended_before_first_native_update_at']=now()
    freeze['previous_manifest_sha256']=sha(original)
    dump(freeze_path,freeze)
    print(json.dumps({'status':'pre_update_amendment_recorded',
        'input_manifest_sha256':sha(manifest_path),'native_manifest_sha256':sha(freeze_path)}))


if __name__=='__main__':main()
