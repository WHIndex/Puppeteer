"""Validate the immutable final algorithm source snapshot and write its manifest."""
import hashlib,json,time
from pathlib import Path
from .generalization_prepare import ROOT,OUT,atomic

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    freeze=json.loads((OUT/'final_algorithm_freeze.json').read_text());snapshot=OUT/'algorithm_source/final';rows=[]
    for rel,expected in freeze['source_hashes'].items():
        source=ROOT/rel;copy=snapshot/rel
        actual=digest(source);copied=digest(copy) if copy.exists() else ''
        rows.append({'relative_path':rel,'frozen_sha256':expected,'working_tree_sha256':actual,'snapshot_sha256':copied,
          'working_tree_matches':actual==expected,'snapshot_matches':copied==expected})
    model=snapshot/'selector_model_FULL.json';model_ok=model.exists() and digest(model)==freeze['model_sha256']
    if not all(r['working_tree_matches'] and r['snapshot_matches'] for r in rows) or not model_ok:
        raise RuntimeError('Final algorithm snapshot no longer matches the freeze')
    atomic(snapshot/'source_hashes.json',{'status':'PASS','algorithm_version':freeze['version'],'files':rows,
      'selector_model_sha256':freeze['model_sha256'],'selector_snapshot_matches':model_ok,
      'final_algorithm_freeze_sha256':digest(OUT/'final_algorithm_freeze.json'),'validated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})

if __name__=='__main__':main()
