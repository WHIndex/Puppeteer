"""Same ID/text/float32-byte fingerprints, without Python float materialization."""
import hashlib
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq


def rows(path, batch_size=1024):
    for batch in pq.ParquetFile(path).iter_batches(batch_size=batch_size, use_threads=False):
        names = batch.schema.names
        ids = batch.column(names.index('hash_id')).to_pylist()
        texts = batch.column(names.index('content')).to_pylist()
        values = batch.column(names.index('embedding'))
        assert not values.null_count
        offsets = values.offsets.to_numpy(zero_copy_only=False)
        lengths = np.diff(offsets)
        assert (lengths == 4096).all(), 'Unexpected NV-Embed dimension'
        floats = values.values.slice(int(offsets[0]), int(offsets[-1]-offsets[0])).to_numpy(zero_copy_only=False)
        vectors = np.asarray(floats, dtype=np.float32).reshape(len(ids), 4096)
        assert np.isfinite(vectors).all(), 'Nonfinite old embedding'
        for key, text, vector in zip(ids, texts, vectors):
            yield key, hashlib.sha256(text.encode() + vector.tobytes()).hexdigest()


def vector_preservation(original, updated):
    from native_runner.task_ledger import GateClosed
    from common import MODEL_DIR
    counts = {}
    for name in ('chunk', 'entity', 'fact'):
        tail = Path(MODEL_DIR) / f'{name}_embeddings/vdb_{name}.parquet'
        old = dict(rows(original / tail))
        seen = set()
        for key, digest in rows(updated / tail):
            if key in old:
                if old[key] != digest:
                    raise GateClosed('ORIGINAL_VECTOR_OR_TEXT_CHANGED:' + name)
                seen.add(key)
        if len(seen) != len(old):
            raise GateClosed('ORIGINAL_VECTOR_MISSING:' + name)
        counts[name] = len(seen)
        print('OLD_VECTOR_VALIDATION', name, counts[name], 'PASS', flush=True)
    return counts
