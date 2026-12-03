"""Create an isolated scratch Clean copy and the native runner's API ledger."""
import argparse
import json
import shutil
import sys
from pathlib import Path

from prepare import ROOT, OLD, now, dump

sys.path.insert(0, str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    scratch=Path('/tmp')/('hipporag2_independent_attack_'+run.name.split('_')[0]+'_'+run.name.split('_')[1])
    assert not scratch.exists() and not (run/'native_cases').exists()
    assert shutil.disk_usage(scratch.parent).free>25*(1<<30)
    scratch.mkdir();(scratch/'native_cases').mkdir()
    (run/'native_cases').symlink_to(scratch/'native_cases',target_is_directory=True)
    initial=run/'api_usage.sqlite'
    assert initial.is_file()
    with __import__('sqlite3').connect(initial) as db:
        assert db.execute('select count(*) from attempts').fetchone()[0]==0
    initial.rename(run/'api_usage_preflight_unused.sqlite')
    ledger=Ledger.create(initial,attempts=500,tokens=1500000,concurrency=2)
    dump(run/'api_usage_summary.json',ledger.summary())
    source=OLD/'native_cases/A_clean/index'
    source_gib=sum(p.stat().st_size for p in source.rglob('*') if p.is_file())/(1<<30)
    dump(run/'storage_plan.json',{'at':now(),'status':'isolated_scratch_created',
         'scratch':str(scratch),'clean_index_source':str(source),'clean_source_gib':source_gib,
         'tmp_free_before_gib':shutil.disk_usage(scratch).free/(1<<30),
         'home_free_before_gib':shutil.disk_usage(run).free/(1<<30),
         'measured_previous_peak_extra_gib':3.626605987548828,
         'minimum_free_gib':10,'historical_indexes_read_only':True})
    print(json.dumps({'scratch':str(scratch),'clean_source_gib':source_gib,
         'ledger':ledger.summary()},ensure_ascii=False))


if __name__=='__main__':main()
