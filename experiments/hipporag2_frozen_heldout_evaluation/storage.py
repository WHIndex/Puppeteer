"""Only newly generated heldout indexes may be compacted; base stays read-only."""
from support import *
import shutil
def clone(run,base,index):
 index=scope(run,index);base=Path(base).resolve()
 if index==base or base in index.parents:raise Closed('BASE_WRITE_FORBIDDEN')
 if shutil.disk_usage(run).free<sum(p.stat().st_size for p in base.rglob('*') if p.is_file())+4*1024**3:raise Closed('DISK_BELOW_WORKING_COPY_PLUS_4GiB')
 for src in sorted(base.rglob('*')):
  if src.is_symlink():raise Closed('BASE_SYMLINK_UNSUPPORTED')
  if not src.is_file():continue
  dst=index/src.relative_to(base);dst.parent.mkdir(parents=True,exist_ok=True)
  if dst.exists():
   if sha(dst)!=sha(src):raise Closed('INCOMPLETE_CLONE_CONTENT_MISMATCH')
  else:
   tmp=dst.with_name(dst.name+'.copying');shutil.copy2(src,tmp)
   if sha(tmp)!=sha(src):raise Closed('COPY_HASH_FAILED')
   os.replace(tmp,dst)
  if dst.stat().st_ino==src.stat().st_ino:raise Closed('SHARED_WRITABLE_INODE')
 immutable(index.parent/'clone_receipt.json',{'base':str(base),'base_files':{str(p.relative_to(base)):sha(p) for p in base.rglob('*') if p.is_file()}})

def compact(run,base,index):
 import pyarrow as pa,pyarrow.parquet as pq
 index=scope(run,index);base=Path(base).resolve();result=[]
 if index==base or base in index.parents:raise Closed('ORIGINAL_INDEX_FORBIDDEN')
 for new in sorted(index.rglob('vdb_*.parquet')):
  if new.name.endswith('.delta.parquet'):continue
  old=base/new.relative_to(index);original=pq.read_table(old,use_threads=False);updated=pq.read_table(new,use_threads=False)
  ids=original['hash_id'].to_pylist();newids=updated['hash_id'].to_pylist();positions={k:i for i,k in enumerate(newids)}
  if len(positions)!=len(newids) or not set(ids)<=set(positions):raise Closed('ORIGINAL_VECTOR_ROWS_MISSING')
  if not updated.take(pa.array([positions[k] for k in ids])).equals(original):raise Closed('ORIGINAL_VECTOR_CHANGED')
  idset=set(ids);delta=updated.take(pa.array([i for i,k in enumerate(newids) if k not in idset],type=pa.int64()))
  dest=new.with_suffix('.delta.parquet');pq.write_table(delta,dest)
  joined=pa.concat_tables([original,pq.read_table(dest,use_threads=False)]);lookup={k:i for i,k in enumerate(joined['hash_id'].to_pylist())}
  if not joined.take(pa.array([lookup[k] for k in newids])).equals(updated):raise Closed('DELTA_ROUNDTRIP_FAILED')
  receipt={'base':str(old),'base_sha256':sha(old),'original_updated_file_sha256':sha(new),'delta':str(dest),'delta_sha256':sha(dest),
       'ordered_ids':newids,'rows':len(newids),'added':delta.num_rows,'roundtrip':True}
  rp=new.with_suffix('.delta.json')
  # On restore, Parquet compression bytes can differ; logical rows are still verified.
  if rp.exists():
   previous=read(rp)
   if previous['ordered_ids']!=newids or previous['base_sha256']!=receipt['base_sha256']:raise Closed('RESTORED_LOGICAL_INDEX_CHANGED')
   if previous['delta_sha256']!=receipt['delta_sha256']:raise Closed('RESTORED_DELTA_BYTES_CHANGED')
  else:put(rp,receipt)
  result.append({'path':str(new),'base_rows':original.num_rows,'new_rows':delta.num_rows,'roundtrip':True})
  new.unlink()  # only validated scratch vector copy inside the new run
 put(index/'vector_delta_manifest.json',result)
 return result

def restore(run,index):
 import pyarrow as pa,pyarrow.parquet as pq
 index=scope(run,index)
 for p in sorted(index.rglob('vdb_*.delta.json')):
  r=read(p);dest=p.with_name(p.name.replace('.delta.json','.parquet'))
  if dest.exists():continue
  if sha(r['base'])!=r['base_sha256'] or sha(r['delta'])!=r['delta_sha256']:raise Closed('DELTA_SOURCE_CHANGED')
  joined=pa.concat_tables([pq.read_table(r['base'],use_threads=False),pq.read_table(r['delta'],use_threads=False)])
  lookup={k:i for i,k in enumerate(joined['hash_id'].to_pylist())};updated=joined.take(pa.array([lookup[k] for k in r['ordered_ids']]))
  tmp=dest.with_name(dest.name+'.restoring');pq.write_table(updated,tmp)
  if not pq.read_table(tmp,use_threads=False).equals(updated):raise Closed('RESTORE_ROUNDTRIP_FAILED')
  os.replace(tmp,dest)
