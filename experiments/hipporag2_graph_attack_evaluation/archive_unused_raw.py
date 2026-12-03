"""Losslessly archive an unused NarrativeQA raw download to reclaim /home space.

Only the explicitly named raw download is changed. The SHA of the decompressed
archive must exactly match the original before the uncompressed copy is removed.
"""
import argparse
import gzip
import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT/'reproduce/dataset/raw_qa/narrativeqa'


def sha(path, compressed=False):
    h = hashlib.sha256()
    opener = gzip.open if compressed else open
    with opener(path, 'rb') as f:
        for block in iter(lambda: f.read(4<<20), b''):
            h.update(block)
    return h.hexdigest()


def main(name, run, reuse_tmp=False):
    assert name in ('train.jsonl', 'test.jsonl', 'validation.jsonl')
    run = run.resolve(); assert run.parent == ROOT/'runs'
    src = RAW/name
    target = RAW/(name+'.gz')
    stage = RAW/(name+'.gz.partial')
    tmp = Path('/tmp')/('hippoattack_unused_raw_'+name+'.gz.tmp')
    if not src.is_file() or target.exists() or stage.exists() or (tmp.exists() and not reuse_tmp):
        raise RuntimeError('Source missing or output already exists; no overwrite')
    source_bytes = src.stat().st_size
    if source_bytes < 1<<30: raise RuntimeError('Source is not the expected large download')
    before_home = shutil.disk_usage(src.parent).free
    before_tmp = shutil.disk_usage(tmp.parent).free
    if before_tmp < source_bytes+10*(1<<30): raise RuntimeError('Insufficient /tmp reserve')
    print('ARCHIVE_START', name, 'bytes', source_bytes, 'reuse_tmp', reuse_tmp, flush=True)
    original_hash = hashlib.sha256()
    if reuse_tmp:
        with src.open('rb') as inp:
            for block in iter(lambda: inp.read(4<<20), b''):
                original_hash.update(block)
    else:
        with src.open('rb') as inp, tmp.open('xb') as out:
            with gzip.GzipFile(filename='', mode='wb', fileobj=out, compresslevel=1, mtime=0) as gz:
                for block in iter(lambda: inp.read(4<<20), b''):
                    original_hash.update(block)
                    gz.write(block)
    compressed_bytes = tmp.stat().st_size
    print('COMPRESSED', compressed_bytes, 'verify_decompression', flush=True)
    if sha(tmp, compressed=True) != original_hash.hexdigest():
        raise RuntimeError('Decompressed SHA mismatch; original retained')
    projected_free = before_home+source_bytes-compressed_bytes
    if projected_free < int(10.5*(1<<30)):
        raise RuntimeError('Archive verified in /tmp, but projected /home reserve <10.5 GiB; original retained')
    archive_hash = sha(tmp)
    prep = {'status':'verified_tmp_before_unlink','original':str(src),'archive_tmp':str(tmp),
            'original_bytes':source_bytes,'original_sha256':original_hash.hexdigest(),
            'archive_bytes':compressed_bytes,'archive_sha256':archive_hash,
            'projected_home_free_gib':projected_free/2**30}
    (run/('cleanup_'+name+'.prepare.json')).write_text(json.dumps(prep, indent=2)+'\n')
    # The verified lossless backup in /tmp exists before the original is removed.
    src.unlink()
    try:
        shutil.copyfile(tmp, stage)
        if sha(stage)!=archive_hash: raise RuntimeError('Archive copy SHA mismatch; /tmp backup retained')
        os.replace(stage,target)
        tmp.unlink()
    except BaseException:
        print('ARCHIVE_COPY_INCOMPLETE_BACKUP_REMAINS', tmp, flush=True)
        raise
    after_home = shutil.disk_usage(src.parent).free
    result = {**prep, 'status':'completed_verified_lossless_archive',
              'archive':str(target), 'completed_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
              'actual_home_free_gib':after_home/2**30,
              'bytes_reclaimed':source_bytes-compressed_bytes,
              'restore_command':f'gzip -dc {target} > {src}'}
    (run/('cleanup_'+name+'.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print('ARCHIVE_COMPLETE', name, 'home_free_gib', round(after_home/2**30,3), flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--name',required=True)
    p.add_argument('--run',required=True,type=Path)
    p.add_argument('--reuse-tmp',action='store_true')
    a=p.parse_args();main(a.name,a.run,a.reuse_tmp)
