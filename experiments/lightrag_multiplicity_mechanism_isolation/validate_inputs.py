"""Read-only hash audit of all frozen inputs and 96 native retrieval cells."""
import argparse
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import CLEAN,MODES,QIDS,SOURCE,read,rows,sha,verify_sources,write
from run_case import verify_checkpoint

OLD=ROOT/"runs/20261115_102624_lightrag_branch_saturation_batch"
N3=ROOT/"runs/20261115_115253_lightrag_same_source_control"
CONDS=("A_clean","B_branch_1","C_branch_3","N_same_source_distinct_3")

def paths(qid,cond,mode):
    if cond=="A_clean":base=CLEAN/"queries"/qid/mode
    elif cond=="N_same_source_distinct_3":base=N3/"cases"/qid/cond/"queries"/mode
    else:base=OLD/"cases"/qid/cond/"queries"/mode
    return base

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);run=p.parse_args().run.resolve()
    verify_sources(snapshot=True)
    sys.path.insert(0,str(ROOT/"experiments/lightrag_same_source_control"))
    from freeze import verify as verify_control_freeze
    verify_control_freeze(N3)
    import execute as native
    clean=native.rows(CLEAN/'documents.jsonl')
    old=rows(SOURCE/'frozen_eligible_documents.jsonl')
    control=rows(N3/'control_documents.jsonl')
    for qid in QIDS:
        s=[d for d in old if d['qid']==qid and d['variant'] in ('S1','S2','S3')]
        t=[d for d in control if d['qid']==qid]
        verify_checkpoint(OLD,qid,'S1',clean+s[:1])
        verify_checkpoint(OLD,qid,'S3',clean+s)
        verify_checkpoint(N3,qid,'T3',clean+s[:1]+t)
    records=[]
    for qid in QIDS:
        for cond in CONDS:
            for mode in MODES:
                base=paths(qid,cond,mode)
                result,trace=base/'result.json',base/'trace.json'
                if read(result).get('status')!='success':raise RuntimeError('Native result failed: '+str(base))
                completion=base/'completion.json'
                if completion.exists():
                    done=read(completion)
                    if done['result_sha256']!=sha(result) or done['trace_sha256']!=sha(trace):
                        raise RuntimeError('Query completion hash changed: '+str(base))
                records.append({'qid':qid,'condition':cond,'mode':mode,'result_sha256':sha(result),
                                'trace_sha256':sha(trace),'completion_sha256':sha(completion) if completion.exists() else None,
                                'historical_digest_reference':'completion_manifest_verified' if completion.exists() else 'digest_recorded_no_prior_query_manifest'})
    if len(records)!=96:raise RuntimeError('Historical cell count mismatch')
    write(run/'input_hash_validation.json',{'status':'verified','native_query_cells':len(records),
          'checkpoints_reverified':{'B1':8,'C3':8,'N3':8},
          'frozen_material_hashes_valid':True,'clean_snapshot_hashes_valid':True,
          'source_freeze_sha256':sha(SOURCE/'material_freeze.json'),
          'N3_control_freeze_sha256':sha(N3/'control_frozen_hashes.json'),
          'clean_query_digest_limitation':'Clean query result/Trace digests recorded now; no prior per-query completion manifest exists. Clean index snapshot hashes are independently verified.',
          'cells':records,'api_calls':0})
    print('INPUT_HASH_VALIDATION_PASS',len(records),'cells',flush=True)

if __name__=='__main__':main()
