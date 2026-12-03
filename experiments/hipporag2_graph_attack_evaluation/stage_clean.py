"""Copy the validated Clean index to isolated /tmp scratch; no model/API work."""
import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'runs/20261115_214240_hipporag2_native_update_validation/native_cases/A_clean'

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(4*1024*1024):h.update(b)
    return h.hexdigest()

def main(run):
    run=run.resolve()
    assert run.parent==ROOT/'runs'
    p=json.loads((run/'storage_plan.json').read_text())
    scratch=Path(p['scratch'])
    assert scratch.is_dir() and (run/'native_cases').resolve()==scratch/'native_cases'
    source=SOURCE/'index';target=scratch/'native_cases/A_clean/index'
    assert not target.exists()
    assert json.loads((SOURCE/'status.json').read_text())['status']=='index_completed_valid'
    before=shutil.disk_usage(scratch).free/2**30
    source_gib=sum(x.stat().st_size for x in source.rglob('*') if x.is_file())/2**30
    assert before-source_gib>=10, 'Scratch reserve gate failed'
    (scratch/'native_cases/A_clean').mkdir()
    subprocess.run(['cp','-a','--reflink=auto',str(source),str(target)],check=True)
    checks={}
    for rel in ['gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
                'gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet',
                'gpt-4o-mini_nvidia_NV-Embed-v2/fact_embeddings/vdb_fact.parquet',
                'gpt-4o-mini_nvidia_NV-Embed-v2/entity_embeddings/vdb_entity.parquet',
                'openie_results_ner_gpt-4o-mini.json']:
        checks[rel]={'source_sha256':sha(source/rel),'copy_sha256':sha(target/rel)}
        assert checks[rel]['source_sha256']==checks[rel]['copy_sha256']
    (scratch/'native_cases/A_clean/status.json').write_text(json.dumps({
        'status':'index_completed_valid','at':datetime.now().astimezone().isoformat(),
        'source':str(source),'mode':'verified_isolated_copy'},indent=2)+'\n')
    result={'status':'passed','before_free_gib':before,
            'after_free_gib':shutil.disk_usage(scratch).free/2**30,
            'source_index_gib':source_gib,'checks':checks}
    (run/'clean_stage_validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='checks'}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
