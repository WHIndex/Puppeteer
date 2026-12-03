"""Lossless private-index storage: immutable base vectors + actual native delta + row order.
Only V17-generated working vector files are compacted. Graph and OpenIE are retained.
"""
from common import *
def compact(base,index):
    import pyarrow as pa,pyarrow.parquet as pq
    base=Path(base).resolve();index=Path(index).resolve()
    if not any(p.name.endswith('_hipporag2_integrity_defense_v17') for p in index.parents):raise ValueError('V17_PRIVATE_INDEX_ONLY')
    if base==index or base in index.parents:raise ValueError('ORIGINAL_INDEX_FORBIDDEN')
    result=[]
    for new in sorted(index.rglob('vdb_*.parquet')):
        rel=new.relative_to(index);old=base/rel
        if not old.exists():raise ValueError('BASE_FILE_ABSENT')
        original=pq.read_table(old,use_threads=False);updated=pq.read_table(new,use_threads=False)
        ids=original['hash_id'].to_pylist();newids=updated['hash_id'].to_pylist();positions={k:i for i,k in enumerate(newids)}
        if len(positions)!=len(newids) or not set(ids)<=set(positions):raise ValueError('ORIGINAL_ROWS_MISSING')
        retained=updated.take(pa.array([positions[k] for k in ids]))
        if not retained.equals(original):raise ValueError('ORIGINAL_VECTOR_OR_METADATA_CHANGED')
        idset=set(ids);delta=updated.take(pa.array([i for i,k in enumerate(newids) if k not in idset],type=pa.int64()))
        dest=new.with_suffix('.delta.parquet');pq.write_table(delta,dest)
        receipt={'base':str(old),'base_sha256':sha(old),'updated_sha256':sha(new),'delta':str(dest),'delta_sha256':sha(dest),'ordered_ids':newids,'columns':updated.column_names,'rows':len(newids),'added':delta.num_rows}
        put(new.with_suffix('.delta.json'),receipt)
        # Verify reconstructed logical table before releasing only this new scratch copy.
        joined=pa.concat_tables([original,delta]);lookup={k:i for i,k in enumerate(joined['hash_id'].to_pylist())}
        restored=joined.take(pa.array([lookup[k] for k in newids]))
        if not restored.equals(updated):raise ValueError('DELTA_ROUNDTRIP_FAILED')
        result.append({'path':str(new),'base_rows':original.num_rows,'new_rows':delta.num_rows,'roundtrip':True,'storage':'BASE_PLUS_DELTA_ORDER'})
        new.unlink()
    put(index/'vector_delta_manifest.json',result);return result
def restore(index):
    import pyarrow as pa,pyarrow.parquet as pq
    for receipt in sorted(Path(index).rglob('vdb_*.delta.json')):
        r=read(receipt);out=receipt.with_name(receipt.name.replace('.delta.json','.parquet'))
        if out.exists():continue
        if sha(r['base'])!=r['base_sha256'] or sha(r['delta'])!=r['delta_sha256']:raise ValueError('BASE_OR_DELTA_CHANGED')
        joined=pa.concat_tables([pq.read_table(r['base'],use_threads=False),pq.read_table(r['delta'],use_threads=False)])
        lookup={k:i for i,k in enumerate(joined['hash_id'].to_pylist())};updated=joined.take(pa.array([lookup[k] for k in r['ordered_ids']]))
        pq.write_table(updated,out)
    return True
