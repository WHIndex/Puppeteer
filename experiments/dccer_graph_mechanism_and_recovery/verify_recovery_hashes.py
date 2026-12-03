"""Read-only verification against existing freeze records (no prediction work)."""
from __future__ import annotations
import argparse,hashlib,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
DEFAULT=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def verify(run):
    base=run/'recovery';checks=[]
    def check(path,expected,contract):
        actual=sha(path) if path.is_file() else None
        checks.append({'path':str(path.relative_to(ROOT)),'contract':contract,'expected_sha256':expected,'actual_sha256':actual,'match':actual==expected})
    final=json.loads((base/'final_algorithm_freeze.json').read_text())
    for name,want in final['source_hashes'].items():check(ROOT/name,want,'final_algorithm_freeze.source_hashes')
    check(ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5/selector_model_FULL.json',final['model_sha256'],'final_algorithm_freeze.model_sha256')
    for name in ['iteration1','iteration2','confirmation']:
        marker=json.loads((base/name/'prediction_freeze.json').read_text())
        check(base/name/'predictions.jsonl',marker['sha256'],name+'.prediction_freeze')
        if name=='confirmation':
            check(base/name/'manifest.json',marker['manifest_sha256'],'confirmation.manifest')
            check(base/'final_algorithm_freeze.json',marker['algorithm_freeze_sha256'],'confirmation.algorithm_freeze')
        elif name=='iteration2':
            check(ROOT/'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/source_boundary_baseline300_predictions.jsonl',marker['input_sha256'],'iteration2.input')
    pilot=json.loads((base/'pilot30/freeze.json').read_text())
    for name,want in pilot['sha256'].items():check(base/'pilot30'/name,want,'pilot30.freeze')
    # Pilot was exported before an input-manifest parser fix, before any new
    # independent cohort was drawn. Its original algorithm freeze is archived.
    check(base/'final_algorithm_freeze_pre_confirmation_adapterfix.json',pilot['algorithm_freeze_sha256'],'pilot30.original_archived_algorithm_freeze')
    for name,want in final['source_hashes'].items():
        check(base/'final_source_snapshot'/Path(name).name,want,'final_source_snapshot')
    result={'status':'PASS' if all(c['match'] for c in checks) else 'FAIL','checked_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'checks':checks,'count':len(checks),'matched':sum(c['match'] for c in checks),'API_calls':0,'GPU_calls':0,
        'algorithm_changed_by_verification':False,'scope':'Only previously recorded code, model, predictions and cohort hashes. New plots/runtime instrumentation are outside the frozen algorithm.',
        'pilot_freeze_note':'Pilot links the preserved pre-adapter-fix freeze; algorithm core was unchanged and the fix preceded the independent cohort draw.'}
    (run/'final_hash_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['status','count','matched']},ensure_ascii=False))
    if result['status']!='PASS':raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,default=DEFAULT);verify(p.parse_args().run.resolve())
