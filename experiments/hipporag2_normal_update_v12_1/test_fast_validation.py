"""Offline positive and mutation tests; no native model initialization."""
import sys, hashlib, tempfile, time
from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import entry
import fast_vector_validation as fast
c = entry.c


def test(run):
    tests = []
    for name in ('chunk', 'entity', 'fact'):
        p = c.CLEAN / c.MODEL_DIR / f'{name}_embeddings/vdb_{name}.parquet'
        slow = {}
        for i, b in enumerate(pq.ParquetFile(p).iter_batches(batch_size=256, use_threads=False)):
            d = b.to_pydict()
            slow.update((k, hashlib.sha256(t.encode()+np.asarray(e,dtype=np.float32).tobytes()).hexdigest())
                        for k,t,e in zip(d['hash_id'],d['content'],d['embedding']))
            if i == 1:
                break
        stream = fast.rows(p, batch_size=256)
        quick = dict(next(stream) for _ in range(len(slow)))
        assert quick == slow
        tests.append({'name': name+'_fingerprint_parity', 'rows': len(slow), 'status':'PASS'})
    # Small real Parquet fixtures exercise mutation, missing ID, and appended rows.
    with tempfile.TemporaryDirectory(dir=run/'tests') as temp:
        a,b = Path(temp)/'original',Path(temp)/'updated'
        def write(base, change=None):
            for name in ('chunk','entity','fact'):
                ids=['id1','id2'];text=['source one','source two'];vectors=[np.zeros(4096,dtype=np.float32),np.ones(4096,dtype=np.float32)]
                if base==b:
                    ids.append('new');text.append('new source');vectors.append(np.full(4096,2,dtype=np.float32))
                    if change=='vector': vectors[0][17]=1
                    if change=='text': text[0]='modified'
                    if change=='missing':ids.pop(0);text.pop(0);vectors.pop(0)
                p=base/c.MODEL_DIR/f'{name}_embeddings/vdb_{name}.parquet';p.parent.mkdir(parents=True,exist_ok=True)
                pq.write_table(pa.table({'hash_id':ids,'content':text,'embedding':vectors}),p)
        write(a);write(b)
        assert fast.vector_preservation(a,b)=={'chunk':2,'entity':2,'fact':2}
        tests.append({'name':'append_allowed','status':'PASS'})
        from native_runner.task_ledger import GateClosed
        for change in ('vector','text','missing'):
            write(b,change)
            try: fast.vector_preservation(a,b)
            except GateClosed: tests.append({'name':change+'_rejected','status':'PASS'})
            else: raise AssertionError(change+' not rejected')
    start=time.monotonic()
    counts=fast.vector_preservation(c.CLEAN,run/'native_conditions/NORMAL_RELATED/index')
    result={'status':'PASS','tests':tests,'full_real_related_counts':counts,
            'full_audit_seconds':time.monotonic()-start,'API_calls':0,
            'fingerprint_definition':'SHA256(UTF8(content) + little/native-endian float32 embedding bytes), keyed by unchanged hash_id; same as frozen original validator',
            'code_sha256':c.sha(fast.__file__)}
    c.put(run/'fast_vector_validation_tests.json',result)
    print(result)


if __name__=='__main__':test(Path(sys.argv[1]).resolve())
