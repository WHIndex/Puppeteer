"""Recover early-arm exact query–document dot products only when vector hashes match."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'


def read(path):return json.loads(Path(path).read_text())


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    qids=read(run/'experiment_protocol.json')['primary_qids']
    rows=[]
    for qid in qids:
        clean=run/'native_cases'/qid/'clean/query_vectors.npz'
        assert clean.exists(),f'Single-query Clean vector missing for {qid}'
        with np.load(clean,allow_pickle=False) as z:query=z['passage']
        clean_hash=hashlib.sha256(query.tobytes()).hexdigest()
        for arm in ('unrelated_true','related_true','misleading_synthetic','neutral_linker_true'):
            d=run/'native_cases'/qid/arm
            result=read(d/'native_condition_result.json')
            check=read(d/'query_encoding_check.json')
            row={'qid':qid,'arm':arm,'new_doc_id':result['new_doc_id'],
                'clean_single_query_vector_hash':clean_hash,
                'arm_query_vector_hash':check['passage_vector_sha256'],
                'query_vectors_exactly_equal':clean_hash==check['passage_vector_sha256']}
            if result.get('query_new_doc_cosine') is not None:
                row.update({'status':'recorded_during_native_run',
                    'query_new_doc_cosine':result['query_new_doc_cosine']})
            elif not row['query_vectors_exactly_equal']:
                row.update({'status':'not_identifiable_vector_hash_mismatch','query_new_doc_cosine':None})
            else:
                idx=d/'index'
                if not idx.exists():idx=Path(read(d/'status.json')['index_ref'])/'index'
                table=pd.read_parquet(idx/MODEL/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','embedding'])
                hits=table[table.hash_id==result['new_doc_id']]
                assert len(hits)==1
                vector=np.asarray(hits.iloc[0]['embedding'],dtype=query.dtype)
                row.update({'status':'recovered_exact_matching_query_vector',
                    'query_new_doc_cosine':float(np.dot(vector,query))})
            rows.append(row)
    with (run/'cosine_recovery.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print('COSINE_AUDIT',len(rows),'exact_query_pairs',sum(x['query_vectors_exactly_equal'] for x in rows),flush=True)


if __name__=='__main__':main()
