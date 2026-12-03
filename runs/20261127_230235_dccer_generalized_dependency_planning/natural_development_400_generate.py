#!/usr/bin/env python3
from __future__ import annotations

import csv, hashlib, json, re, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path('/home/wanghui/rag/hippoattack')
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
SEED='dccer-typed-dependency-natural-dev400-v1-20261127'
PRIOR_DEV=Path('/tmp/dccer_new_development_manifest.json')
SEALED=Path('/tmp/dccer_sealed_manifest.json')

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def norm(v):return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',str(v)).encode('ascii','ignore').decode().lower()))
def anchors(row):
 q=norm(row['question']);qt=set(q.split());out=[]
 for title in row['context']['title']:
  t=norm(title);tt=set(t.split())
  if len(t)>=3 and (t in q or (len(tt)>=2 and len(tt&qt)/len(tt)>=.8)):out.append(t)
 return sorted(set(out))
def operation(question):
 q=norm(question)
 if re.match(r'^(?:are|were|do|did|is|was|does)\b',q) and any(x in q for x in (' same ',' both ',' originate ',' share ')):return 'BOOLEAN_COMPARISON'
 if any(x in q for x in (' earlier',' later',' first',' older',' younger',' before',' after')):return 'TEMPORAL_SELECTION_OR_COMPARISON'
 if any(x in q for x in (' more ',' less ',' greater ',' fewer ',' longer ',' shorter ',' higher ',' lower ')):return 'NUMERIC_SELECTION_OR_COMPARISON'
 if (q.startswith('which ') or q.startswith('who ')) and ' or ' in q:return 'ENTITY_SELECTION'
 if any(x in q for x in ('father','mother','grandfather','grandmother','parent','son','daughter','sibling','brother','sister','spouse','husband','wife','mother in law','father in law')):return 'COMPOSITIONAL_KINSHIP'
 return 'SINGLE_CHAIN_RELATION'
def csv_qids(path):
 if not path.exists():return set()
 with path.open(encoding='utf-8-sig') as f:return {r.get('qid','') for r in csv.DictReader(f) if r.get('qid')}
def exclusions():
 src={
 'DEV50':csv_qids(ROOT/'runs/20261127_175154_dccer_priority_local_index/frozen_dev_qids.csv'),
 'TEST200':csv_qids(ROOT/'runs/20261126_181649_dccer_goldblind_independent_e2e/e2e_cohort_manifest.csv'),
 'BASELINE300':csv_qids(ROOT/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv'),
 'DEV60':csv_qids(ROOT/'runs/20261124_143336_native_v2_candidate_generation_improvement/dev60_full_results.csv')}
 src['CONFIRM240']={r['qid'] for r in json.loads((ROOT/'runs/20261124_150553_sgdpc_confirm240_and_goldblind_protocol/confirm240_input_manifest.json').read_text())['rows']}
 src['HOLDOUT100']=set(json.loads((ROOT/'runs/20261126_091032_sgdpc_open_pattern_candidate_generation/new_holdout_split_manifest.json').read_text())['qids'])
 src['BUDGET_COHORT']=set(json.loads((ROOT/'runs/20261126_105914_budget_conditioned_rag_integrity_research/budget_experiment_manifest.json').read_text())['qids'])
 old=json.loads((ROOT/'runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/new_2wiki_split_manifest.json').read_text())
 src['OLD_SPLIT_DEV']=set(old['dev_qids']);src['OLD_SPLIT_TEST']=set(old['sealed_test_qids'])
 return src,set().union(*src.values())

def main():
 prior=json.loads(PRIOR_DEV.read_text());sealed=json.loads(SEALED.read_text())
 if sealed['status']!='SEALED_EVALUATION_NOT_ACCESSED' or sealed.get('anchor_overlap_dev')!=0:raise RuntimeError('sealed contract invalid')
 prior_ids={x['qid'] for x in prior['items']};sealed_ids={x['qid'] for x in sealed['items']}
 prior_groups={x['anchor_group_id'] for x in prior['items']};sealed_groups={x['anchor_group_id'] for x in sealed['items']}
 sources,historical=exclusions();skip=historical|prior_ids|sealed_ids
 # Sealed rows are skipped before question/context access. Their prior split
 # contract proves they are singleton anchor-components, so omitting them does
 # not disconnect any candidate component.
 rows=[];by={};parent={};size={};owner={}
 def find(x):
  while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
  return x
 def union(a,b):
  a,b=find(a),find(b)
  if a==b:return
  if size[a]<size[b]:a,b=b,a
  parent[b]=a;size[a]+=size[b]
 for line in RAW.open():
  raw=json.loads(line);qid=raw['id']
  if qid in sealed_ids:continue
  a=anchors(raw);row={'qid':qid,'question':raw['question'],'anchors':a};rows.append(row);by[qid]=row;parent[qid]=qid;size[qid]=1
  for key in a:
   if key in owner:union(qid,owner[key])
   else:owner[key]=qid
 groups=defaultdict(list)
 for r in rows:groups[find(r['qid'])].append(r)
 hist_anchors={a for qid in historical if qid in by for a in by[qid]['anchors']}
 candidates=[]
 for group in groups.values():
  if len(group)!=1:continue
  r=group[0]
  if r['qid'] in skip or set(r['anchors'])&hist_anchors:continue
  gid=digest(r['anchors'])[:20]
  if gid in prior_groups or gid in sealed_groups:continue
  r['anchor_group_id']=gid;r['selection_rank']=hashlib.sha256(f'{SEED}|{r["qid"]}'.encode()).hexdigest()
  candidates.append(r)
 selected=sorted(candidates,key=lambda r:r['selection_rank'])[:400]
 if len(selected)!=400:raise RuntimeError('not enough natural candidates')
 for r in selected:r['operation']=operation(r['question'])
 manifest={'status':'FROZEN_NATURAL_NEW_DEVELOPMENT_BEFORE_LABEL_ACCESS','schema':'dccer-typed-qdp-natural-dev-v1',
  'source':str(RAW),'source_sha256':sha(RAW),'seed':SEED,
  'selection_rule':'remaining singleton anchor-components; ascending SHA256(seed|qid); no operation quota and no label/outcome filter',
  'count':400,'items':[{k:r[k] for k in ('qid','question','operation','anchors','anchor_group_id','selection_rank')} for r in selected],
  'operation_distribution_post_selection':dict(Counter(r['operation'] for r in selected)),
  'historical_exclusion_union':len(historical),'prior_development200_excluded':len(prior_ids),'sealed300_qids_excluded_without_content_access':len(sealed_ids),
  'qid_overlap_historical':len({r['qid'] for r in selected}&historical),'qid_overlap_prior_dev':len({r['qid'] for r in selected}&prior_ids),'qid_overlap_sealed':len({r['qid'] for r in selected}&sealed_ids),
  'anchor_group_overlap_prior_dev':len({r['anchor_group_id'] for r in selected}&prior_groups),'anchor_group_overlap_sealed':len({r['anchor_group_id'] for r in selected}&sealed_groups),
  'runtime_gold_access':False,'answer_fields_used_for_selection':False,'evidence_fields_used_for_selection':False,
  'sealed_question_or_context_accessed':False,'prior_dev_manifest_sha256':sha(PRIOR_DEV),'sealed_manifest_sha256':sha(SEALED)}
 manifest['qid_sha256']=digest([r['qid'] for r in selected])
 Path('/tmp/dccer_natural_dev400_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 audit=f'''# DCCER自然分布NEW_DEVELOPMENT400划分审计

- 状态：`FROZEN_NATURAL_NEW_DEVELOPMENT_BEFORE_LABEL_ACCESS`。
- 规模：400题；QID Hash：`{manifest['qid_sha256']}`。
- 选择规则：在历史集合、平衡开发200和密封300之外的单例anchor组件中，按`SHA256(seed|qid)`自然取前400；没有操作类型配额。
- 操作分布仅在400题冻结后计算：{manifest['operation_distribution_post_selection']}。
- 与历史QID、开发200、密封300的QID重叠均为0；与开发200、密封300的anchor组重叠均为0。

## 密封边界

只读取密封manifest中的QID、状态与已冻结anchor组ID。扫描原始数据时，密封QID在访问`question`或`context`前即跳过；没有读取密封问题、上下文、答案或证据字段。

## Gold边界

选择函数访问非密封候选的`id`、`question`和`context.title`以构建anchor组件；`answer`、`evidences`和`supporting_facts`不参与选择、排序或分组。操作分类在Hash选出400题后才运行，因此不影响入选概率。

## 限制

仍要求anchor组件为单例，以严格避免实体泄漏；这会偏向低复用实体。除此之外没有按问题操作、算法覆盖、Clean正确率或攻击结果进行配额或筛选。
'''
 Path('/tmp/dccer_natural_dev400_audit.md').write_text(audit)
 print(json.dumps({'count':400,'qid_sha256':manifest['qid_sha256'],'ops':manifest['operation_distribution_post_selection'],'candidate_pool':len(candidates)},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
