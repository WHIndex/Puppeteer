"""Offline analysis entry point; never calls a model."""
from support import *
from analysis_core import analyze
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True);a=p.parse_args()
    with no_network(): print(json.dumps(analyze(a.run_dir),ensure_ascii=False))
