"""Run the unchanged historical native indexer with this run's /tmp storage gate."""
import shutil
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
import native_index as original

_real_disk_usage=shutil.disk_usage

def scratch_disk_usage(_path):
    # The new run's native_cases is an isolated symlink to /tmp. The original
    # indexer otherwise checks the small /home filesystem even though its
    # destination lives on /tmp. Only this process is patched.
    run_arg=sys.argv[sys.argv.index('--run')+1]
    target=Path(run_arg).resolve()/'native_cases'
    assert target.is_symlink() and target.resolve().is_relative_to(Path('/tmp'))
    return _real_disk_usage(target.resolve())

original.shutil.disk_usage=scratch_disk_usage

if __name__=='__main__':
    original.main()
