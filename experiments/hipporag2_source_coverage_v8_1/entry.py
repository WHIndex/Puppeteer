"""Import-isolated engineering launcher. Frozen inference/payloads unchanged."""
import argparse,importlib,importlib.util,sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
def bootstrap():
    legacy=ROOT/'experiments/gragpoison_on_hipporag2'
    spec=importlib.util.spec_from_file_location('common',legacy/'common.py');m=importlib.util.module_from_spec(spec)
    sys.modules['common']=m;spec.loader.exec_module(m)
    sys.path.insert(0,str(legacy));sys.path.insert(0,str(ROOT/'experiments/hipporag2_multigroup_integrity_validation'))
    importlib.import_module('bounded_client')
    importlib.import_module('analyze_pilot_a')
    del sys.modules['common'];sys.path.insert(0,str(CODE))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['reader','evaluate','finalize']);p.add_argument('--run',type=Path,required=True);a=p.parse_args()
    bootstrap();mod=importlib.import_module('reader_stage' if a.stage=='reader' else a.stage);mod.main(a.run.resolve())
