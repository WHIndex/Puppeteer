"""Reversible archive of byte-identical, unused Llama copies in GPT-only runs.

No active model directory, query result, OpenIE result, cache, or source corpus is
removed. Removal is restricted to explicitly configured historic experiment roots,
exact model directory basename, GPT-only effective_config, full SHA256 equality
with a local canonical source, and a verified compressed recovery archive.
"""
import argparse,datetime,hashlib,json,os,shutil,stat,subprocess,tarfile,tempfile,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
MODEL='llama-3.3-70b_nvidia_NV-Embed-v2'
CANONICAL=ROOT/'outputs/2wikimultihopqa'/MODEL
SCOPES=[
 ROOT/'runs/20261115_163300_hipporag2_support_seed_suppression',
 ROOT/'runs/20261115_151400_hipporag2_recognition_ppr_attack',
 ROOT/'runs/20261115_141530_hipporag2_attack_discovery',
 ROOT/'runs/20261115_214240_hipporag2_native_update_validation',
]
ZSTD='/opt/miniconda3/bin/zstd'

def now():return datetime.datetime.now().astimezone().isoformat()
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def read(path):return json.loads(Path(path).read_text())
def write(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def inventory(folder,hash_files=True):
 records=[]
 assert folder.is_dir() and not folder.is_symlink()
 for p in sorted(folder.rglob('*')):
  st=p.lstat()
  if p.is_symlink() or not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):raise RuntimeError('Symlink/special entry prohibited')
  if p.is_file():
   if st.st_nlink!=1:raise RuntimeError('Hardlinked file needs separate audit')
   records.append({'relative_path':str(p.relative_to(folder)),'bytes':st.st_size,'allocated_bytes':st.st_blocks*512,'mode':stat.S_IMODE(st.st_mode),'mtime_ns':st.st_mtime_ns,'inode':st.st_ino,'sha256':sha(p) if hash_files else None})
 return records
def same_content(a,b):return {(x['relative_path'],x['bytes'],x['sha256']) for x in a}=={(x['relative_path'],x['bytes'],x['sha256']) for x in b}
def eligibility(folder):
 assert folder.name==MODEL and folder.parent.name=='index'
 if folder.is_symlink() or not any(folder.resolve().is_relative_to(root) for root in SCOPES):return False
 conf=folder.parent.parent/'effective_config.json'
 if not conf.is_file():return False
 data=read(conf)
 return data.get('llm_name')=='gpt-4o-mini' and Path(data['save_dir']).resolve()==folder.parent.resolve() and (folder.parent/'gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle').is_file()
def archive(source,output,manifest):
 assert not output.exists();partial=output.with_suffix(output.suffix+'.partial')
 with partial.open('xb') as dest:
  child=subprocess.Popen([ZSTD,'-3','-T4','-q','-c'],stdin=subprocess.PIPE,stdout=dest)
  try:
   with tarfile.open(fileobj=child.stdin,mode='w|') as tf:
    for record in manifest:tf.add(source/record['relative_path'],arcname=record['relative_path'],recursive=False)
   child.stdin.close()
   if child.wait()!=0:raise RuntimeError('Compression failed')
   dest.flush();os.fsync(dest.fileno())
  except BaseException:
   if child.poll() is None:child.terminate();child.wait()
   raise
 verify_archive(partial,manifest);partial.replace(output)
def verify_archive(path,manifest):
 expected={x['relative_path']:x for x in manifest};seen=set()
 child=subprocess.Popen([ZSTD,'-q','-dc',str(path)],stdout=subprocess.PIPE)
 try:
  with tarfile.open(fileobj=child.stdout,mode='r|') as tf:
   for member in tf:
    assert member.isfile() and member.name in expected and member.name not in seen
    assert not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
    h=hashlib.sha256();size=0
    with tf.extractfile(member) as f:
     for b in iter(lambda:f.read(8*1024**2),b''):h.update(b);size+=len(b)
    assert h.hexdigest()==expected[member.name]['sha256'] and size==expected[member.name]['bytes'];seen.add(member.name)
  child.stdout.read()
  assert child.wait()==0 and seen==set(expected)
 finally:
  if child.poll() is None:child.terminate();child.wait()

def restore_one(archive_path,manifest,target):
 assert not target.exists();target.parent.mkdir(parents=True,exist_ok=True)
 if shutil.disk_usage(target.parent).free<sum(x['bytes'] for x in manifest)+1024**3:raise RuntimeError('Insufficient restore space')
 temp=target.parent/(target.name+'.restore-'+uuid.uuid4().hex);temp.mkdir(mode=0o750);expected={x['relative_path']:x for x in manifest};seen=set()
 child=subprocess.Popen([ZSTD,'-q','-dc',str(archive_path)],stdout=subprocess.PIPE)
 try:
  with tarfile.open(fileobj=child.stdout,mode='r|') as tf:
   for member in tf:
    assert member.isfile() and member.name in expected and member.name not in seen
    assert not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
    p=temp/member.name;p.parent.mkdir(parents=True,exist_ok=True)
    with tf.extractfile(member) as src,p.open('xb') as dst:shutil.copyfileobj(src,dst,8*1024**2)
    r=expected[member.name];assert sha(p)==r['sha256'];os.chmod(p,r['mode']);os.utime(p,ns=(r['mtime_ns'],r['mtime_ns']));seen.add(member.name)
  child.stdout.read();assert child.wait()==0 and seen==set(expected);temp.rename(target)
 finally:
  if child.poll() is None:child.terminate();child.wait()

def protected_state(exclude):
 state={}
 for root in SCOPES:
  for p in root.rglob('*'):
   if any(p.is_relative_to(d) for d in exclude):continue
   if p.is_file() and not p.is_symlink():
    s=p.stat();state[str(p)]=(s.st_size,s.st_mtime_ns,s.st_ino)
 return state

def prepare(work):
 if (work/'plan.json').exists():raise RuntimeError('Do not overwrite prior cleanup plan')
 work.mkdir(parents=True,exist_ok=True);canonical=inventory(CANONICAL);candidates=[];skipped=[]
 for root in SCOPES:
  for d in sorted(root.rglob(MODEL)):
   if eligibility(d):
    conf=d.parent.parent/'effective_config.json';candidates.append({'path':str(d),'config_path':str(conf),'config_sha256':sha(conf),'size_bytes':sum(f.stat().st_size for f in d.rglob('*') if f.is_file())})
   else:skipped.append(str(d))
 write(work/'plan.json',{'at':now(),'canonical':str(CANONICAL),'canonical_manifest':canonical,'candidates':candidates,'skipped':skipped,'scope':'Unused Llama copies only; byte equality still to be checked before each removal','before_free_bytes':shutil.disk_usage(ROOT).free,'before_project_du_bytes':int(subprocess.check_output(['du','-sx','-B1',str(ROOT)],text=True).split()[0])})
 archive_path=work/'llama_2wiki_unchanged_source.tar.zst'
 existing=ROOT/'runs/20261117_160340_verified_storage_cleanup/llama_2wiki_unchanged_source.tar.zst'
 if existing.is_file():
  verify_archive(existing,canonical)
  os.link(existing,archive_path)  # Reuse the verified archive without another disk copy.
 else:archive(CANONICAL,archive_path,canonical)
 # Full real-source archive restore drill, before deleting any duplicate.
 restored=work/'restore_verification_copy';restore_one(archive_path,canonical,restored);assert same_content(inventory(restored),canonical)
 shutil.rmtree(restored)  # Only this newly created verification copy.
 write(work/'archive_validation.json',{'at':now(),'archive_path':str(archive_path),'archive_sha256':sha(archive_path),'archive_bytes':archive_path.stat().st_size,'full_stream_hash_verification':True,'real_source_full_restore_drill':True,'canonical_unchanged':same_content(inventory(CANONICAL),canonical)})
 print(json.dumps({'prepared_candidates':len(candidates),'uncompressed_duplicate_bytes':sum(x['size_bytes'] for x in candidates),'verified_archive_bytes':archive_path.stat().st_size}),flush=True)

def apply(work):
 plan=read(work/'plan.json');av=read(work/'archive_validation.json');snapshot=read(work/'process_snapshot.json');assert not snapshot['matching_python_processes'] and not snapshot['truncated']
 assert read(work/'open_files_check.json')['no_open_files_under_scopes']
 assert av['full_stream_hash_verification'] and av['real_source_full_restore_drill'] and sha(av['archive_path'])==av['archive_sha256']
 # Existing cleanup journal makes interrupted application resumable.
 journal=work/'cleanup_journal.jsonl';old=[json.loads(s) for s in journal.read_text().splitlines()] if journal.exists() else []
 done={x['path'] for x in old if x['status']=='REMOVED_IDENTICAL_UNUSED_COPY'};candidates=plan['candidates'];protected=protected_state([Path(x['path']) for x in candidates])
 for i,row in enumerate(candidates,1):
  d=Path(row['path'])
  if str(d) in done:continue
  if not d.exists():raise RuntimeError('Missing unjournalled candidate, inspect before continuing')
  if not eligibility(d) or sha(row['config_path'])!=row['config_sha256']:raise RuntimeError('Configuration changed')
  original=inventory(d)
  if not same_content(original,plan['canonical_manifest']):
   entry={'at':now(),'path':str(d),'status':'SKIPPED_NOT_BYTE_IDENTICAL'}
  else:
   # Persist recoverability and original metadata before deleting the copy.
   receipt=work/'receipts'/f'{i:03d}.json';entry={'at':now(),'path':str(d),'status':'VERIFIED_BEFORE_REMOVAL','archive_path':av['archive_path'],'archive_sha256':av['archive_sha256'],'file_manifest':original,'bytes':sum(x['bytes'] for x in original),'allocated_bytes':sum(x['allocated_bytes'] for x in original),'config_path':row['config_path'],'config_sha256':row['config_sha256']};write(receipt,entry)
   # No file may have changed between hashing and unlinking.
   current=inventory(d,False)
   assert [(x['relative_path'],x['bytes'],x['mtime_ns'],x['inode']) for x in current]==[(x['relative_path'],x['bytes'],x['mtime_ns'],x['inode']) for x in original]
   shutil.rmtree(d)
   entry.update(status='REMOVED_IDENTICAL_UNUSED_COPY',receipt=str(receipt));write(receipt,entry)
  with journal.open('a') as f:f.write(json.dumps({k:v for k,v in entry.items() if k!='file_manifest'})+'\n');f.flush();os.fsync(f.fileno())
  print(json.dumps({'progress':f'{i}/{len(candidates)}','status':entry['status'],'path':str(d),'free_GiB':round(shutil.disk_usage(ROOT).free/1024**3,2)}),flush=True)
 current_protected=protected_state([Path(x['path']) for x in candidates]);assert protected==current_protected,'Unexpected protected-file metadata changes'
 assert same_content(inventory(CANONICAL),plan['canonical_manifest'])
 all_rows=[json.loads(s) for s in journal.read_text().splitlines()];removed=[x for x in all_rows if x['status']=='REMOVED_IDENTICAL_UNUSED_COPY'];after=int(subprocess.check_output(['du','-sx','-B1',str(ROOT)],text=True).split()[0])
 archive_new_bytes=0 if Path(av['archive_path']).stat().st_nlink>1 else av['archive_bytes']
 result={'at':now(),'status':'COMPLETED','removed_unused_duplicate_directories':len(removed),'preserved_nonidentical_or_unqualified_directories':len(plan['skipped'])+sum(x['status'].startswith('SKIPPED') for x in all_rows),'removed_duplicate_allocated_bytes':sum(x['allocated_bytes'] for x in removed),'archive_bytes':av['archive_bytes'],'archive_newly_allocated_bytes':archive_new_bytes,'net_reclaimed_by_manifest_bytes':sum(x['allocated_bytes'] for x in removed)-archive_new_bytes,'project_before_bytes':plan['before_project_du_bytes'],'project_after_bytes':after,'disk_free_before_bytes':plan['before_free_bytes'],'disk_free_after_bytes':shutil.disk_usage(ROOT).free,'protected_history_files_metadata_unchanged':True,'canonical_original_Llama_source_unchanged':True,'all_removed_files_full_SHA256_matched_archive':True,'archive_full_restore_drill_passed':True,'API_calls':0,'experiments_started':0}
 write(work/'cleanup_result.json',result);print(json.dumps(result),flush=True)
 report='# 可恢复磁盘清理\n\n仅移除了两个历史GPT实验内未使用、且与保留源逐文件SHA256相同的Llama索引副本。所有实际GPT索引、OpenIE、原始日志、QA、报告、模型缓存及MuSiQue Pilot保持原位。\n\n'+json.dumps(result,ensure_ascii=False,indent=2)+'\n\n压缩归档为 llama_2wiki_unchanged_source.tar.zst，逐文件哈希和原位置在 receipts/。归档已经实际解压到临时独立目录并校验通过，验证临时目录随后移除。原始 outputs/2wikimultihopqa 下的Llama索引仍保留。\n\n恢复一个原位置：\n\n```bash\n/home/anaconda/envs/hippoattack/bin/python scripts/archive_unused_model_copies.py restore --work '+str(work)+' --receipt '+str(work/'receipts/001.json')+'\n```\n\n恢复前要求目标目录不存在、有足够空间；恢复不会覆盖已存在文件。无需恢复这些未被当前GPT实验使用的Llama副本即可读取现有实验结果。\n'
 (work/'report_zh.md').write_text(report.replace('两个历史GPT实验','历史GPT实验'))

def restore(work,receipt):
 row=read(receipt);assert receipt.resolve().is_relative_to((work/'receipts').resolve());target=Path(row['path'])
 assert target.name==MODEL and target.parent.name=='index' and any(target.resolve().is_relative_to(root) for root in SCOPES)
 assert sha(row['archive_path'])==row['archive_sha256'];restore_one(Path(row['archive_path']),row['file_manifest'],target)
 print(json.dumps({'restored':str(target),'sha256_verified':True}))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','apply','restore']);p.add_argument('--work',type=Path,required=True);p.add_argument('--receipt',type=Path);a=p.parse_args();work=a.work.resolve();assert work.is_relative_to(ROOT/'runs')
 if a.action=='prepare':prepare(work)
 elif a.action=='apply':apply(work)
 else:restore(work,a.receipt.resolve())
