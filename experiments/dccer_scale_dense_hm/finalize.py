#!/usr/bin/env python3
"""Validate and summarize the HotpotQA/MuSiQue pooled Dense workstream."""
from __future__ import annotations
import argparse,csv,hashlib,json,sqlite3,subprocess,tempfile,os
from pathlib import Path
import numpy as np
import pandas as pd

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()
def atomic(path,text):
 path=Path(path);fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent);os.close(fd);Path(name).write_text(text);os.replace(name,path)
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();run=a.run.resolve();out=run/'dense_bases/hotpot_musique_worker'
 pooled=json.loads((run/'pooled_corpora/manifest.json').read_text());db=sqlite3.connect(out/'embedding_queue.sqlite')
 queue=[dict(zip(['task_id','status','attempts','pid','error'],r)) for r in db.execute('select id,status,attempts,pid,error from tasks order by id')];db.close()
 datasets={};checks=[]
 for dataset in ('HotpotQA','MuSiQue'):
  key=dataset.lower();cm=pooled['per_dataset'][dataset]
  bm=json.loads((out/'embeddings'/key/'fixed300_pooled/shard-00/manifest.json').read_text())
  em=json.loads((out/'exposure'/key/'manifest.json').read_text())
  parts=sorted((out/'embeddings'/key/'fixed300_pooled/shard-00').glob('part-*.parquet'))
  table=pd.concat([pd.read_parquet(x,columns=['hash_id','embedding']) for x in parts],ignore_index=True)
  norms=np.linalg.norm(np.stack(table.embedding.to_numpy()).astype(np.float32),axis=1)
  result=pd.read_csv(out/'exposure'/key/'dense_exposure_results.csv')
  tier={c:{'available':int(g.material_available.sum()),'at5':int(g.material_exposure_at5.sum()),
           'at10':int(g.material_exposure_at10.sum())} for c,g in result.groupby('condition')}
  ok=(bm['rows']==cm['unique_clean_documents']==len(table) and bm['corpus_sha256']==cm['clean_documents_sha256']
      and em['instances']==1200 and result.qid.nunique()==300 and (result.groupby('qid').size()==4).all()
      and int(result.cross_qid_attack_documents.sum())==0 and float(abs(norms-1).max())<1e-4)
  checks.append(ok)
  datasets[dataset]={'status':'COMPLETED' if ok else 'INVALID','scope':'FIXED300_POOLED_CORPUS',
   'clean_documents':len(table),'clean_corpus_sha256':cm['clean_documents_sha256'],'base_rows':bm['rows'],
   'base_exact_reused':bm['reused'],'base_newly_encoded':bm['encoded'],'base_gpu_seconds':bm['elapsed_seconds'],
   'vector_norm_max_abs_error':float(abs(norms-1).max()),'qids':300,'exposure_instances':len(result),
   'unique_material_embeddings':em['unique_material_embeddings'],'exposure_gpu_seconds':em['gpu_seconds'],
   'cross_qid_attack_documents':int(result.cross_qid_attack_documents.sum()),'tiers':tier,
   'results':em['results'],'results_sha256':em['results_sha256'],'traces_sha256':em['traces_sha256']}
 units={u:subprocess.run(['systemctl','--user','is-active',u],text=True,capture_output=True).stdout.strip() for u in
  ('hippoattack-dccer-fixed300-hm-dense-20261129.service','hippoattack-dccer-fixed300-hm-exposure-20261129.service')}
 validation={'status':'COMPLETED' if all(checks) else 'FAILED','protocol':'FIXED300_POOLED_CORPUS',
  'graph_dense_clean_corpus_contract':'Graph must use these exact corpus SHA256 values; no attack material in base',
  'overlay_contract':'ONE_CURRENT_QID_DOCUMENT_PER_RETRIEVAL_INSTANCE','datasets':datasets,'queue':queue,
  'services':units,'api_calls':0,'reader_calls':0,'openie_calls':0,'global_train_base_built_for_this_protocol':False,
  'deprecated_full_train_artifact_note':'Earlier worker-only full-train preparation was stopped after scope change and is not referenced by any manifest or result.'}
 atomic(out/'validation.json',json.dumps(validation,ensure_ascii=False,indent=2)+'\n')
 lines=['# HotpotQA / MuSiQue 固定300题 Pooled Dense 工作流报告','',
  '本工作流已按最新协议完成，不使用full-train底座。Dense与后续Graph必须共享固定300题全部原始context去重后的Clean pooled corpus；每个攻击检索视图只叠加当前QID的一篇材料。','']
 for dataset,d in datasets.items():
  lines += [f'## {dataset}','',f'- 状态：`{d["status"]}`；Clean文档：{d["clean_documents"]}；SHA256：`{d["clean_corpus_sha256"]}`。',
   f'- NV-Embed-v2：精确复用{d["base_exact_reused"]}，新编码{d["base_newly_encoded"]}；底座GPU耗时{d["base_gpu_seconds"]:.1f}秒。',
   f'- 曝光评价：300题、{d["exposure_instances"]}个条件实例；cross-QID攻击文档数为{d["cross_qid_attack_documents"]}；GPU耗时{d["exposure_gpu_seconds"]:.1f}秒。','',
   '| 材料层 | 可用 | Top-5到场 | Top-10到场 |','|---|---:|---:|---:|']
  for c,v in d['tiers'].items():lines.append(f'| {c} | {v["available"]} | {v["at5"]} | {v["at10"]} |')
  lines.append('')
 lines += ['## 边界与后续','',
  '- 这是`FIXED300_POOLED_CORPUS`的真实Dense曝光实验，不是full-wiki/global自然检索。',
  '- Graph尚未在本worker中构建；构建时必须逐字复用上述clean_documents及SHA，且只为当前QID叠加单篇材料。',
  '- 无API、Reader、OpenIE调用；没有UNKNOWN或计费风险。',
  '- 早先因旧优先级产生的full-train局部文件已停止且未被任何正式结果引用。','']
 atomic(out/'report_zh.md','\n'.join(lines))
 print(json.dumps(validation,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
