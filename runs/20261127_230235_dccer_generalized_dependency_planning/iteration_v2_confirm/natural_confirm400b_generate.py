#!/usr/bin/env python3
from __future__ import annotations

import hashlib, importlib.util, json
from collections import defaultdict
from pathlib import Path

SPEC=importlib.util.spec_from_file_location('base','/tmp/dccer_natural_dev400_generate.py')
base=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(base)
ROOT,RAW=base.ROOT,base.RAW
SEED='dccer-typed-dependency-natural-confirm400b-v1-20261127'
DEV200=Path('/tmp/dccer_new_development_manifest.json')
SEALED300=Path('/tmp/dccer_sealed_manifest.json')
NATURAL400A=Path('/tmp/dccer_natural_dev400_manifest.json')

def main():
 dev=json.loads(DEV200.read_text());sealed=json.loads(SEALED300.read_text());nat=json.loads(NATURAL400A.read_text())
 if sealed['status']!='SEALED_EVALUATION_NOT_ACCESSED':raise RuntimeError('sealed300 state changed')
 dev_ids={x['qid'] for x in dev['items']};sealed_ids={x['qid'] for x in sealed['items']};nat_ids={x['qid'] for x in nat['items']}
 prior_ids=dev_ids|sealed_ids|nat_ids
 prior_groups={x['anchor_group_id'] for x in dev['items']}|{x['anchor_group_id'] for x in sealed['items']}|{x['anchor_group_id'] for x in nat['items']}
 sources,historical=base.exclusions()
 # All three prior split families were frozen from singleton anchor-components.
 # Skip them before accessing question/context; they cannot connect two remaining components.
 skip_before_content=prior_ids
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
  if qid in skip_before_content:continue
  anchors=base.anchors(raw);row={'qid':qid,'anchors':anchors};rows.append(row);by[qid]=row;parent[qid]=qid;size[qid]=1
  for anchor in anchors:
   if anchor in owner:union(qid,owner[anchor])
   else:owner[anchor]=qid
 groups=defaultdict(list)
 for row in rows:groups[find(row['qid'])].append(row)
 historical_anchors={a for qid in historical if qid in by for a in by[qid]['anchors']}
 candidates=[]
 for group in groups.values():
  if len(group)!=1:continue
  row=group[0]
  if row['qid'] in historical or set(row['anchors'])&historical_anchors:continue
  gid=base.digest(row['anchors'])[:20]
  if gid in prior_groups:continue
  row['anchor_group_id']=gid;row['selection_rank']=hashlib.sha256(f'{SEED}|{row["qid"]}'.encode()).hexdigest();candidates.append(row)
 selected=sorted(candidates,key=lambda row:row['selection_rank'])[:400]
 if len(selected)!=400:raise RuntimeError('insufficient candidates')
 selected_ids={x['qid'] for x in selected};selected_groups={x['anchor_group_id'] for x in selected}
 manifest={'status':'SEALED_NATURAL_CONFIRM400_B_NOT_ACCESSED','schema':'dccer-typed-qdp-natural-confirm-v1',
  'source_sha256':base.sha(RAW),'seed':SEED,
  'selection_rule':'remaining singleton anchor-components after all historical/dev/sealed/natural-A exclusions; ascending SHA256(seed|qid); no operation quota or label/outcome filter',
  'count':400,'items':[{'qid':x['qid'],'anchor_group_id':x['anchor_group_id'],'status':'SEALED_NOT_ACCESSED'} for x in selected],
  'qid_sha256':base.digest([x['qid'] for x in selected]),'operation_distribution_hidden_until_v2_freeze':True,
  'qid_overlap_historical':len(selected_ids&historical),'qid_overlap_dev200':len(selected_ids&dev_ids),'qid_overlap_sealed300':len(selected_ids&sealed_ids),'qid_overlap_natural400a':len(selected_ids&nat_ids),
  'anchor_group_overlap_all_prior':len(selected_groups&prior_groups),'runtime_gold_access':False,
  'answer_fields_used_for_selection':False,'evidence_fields_used_for_selection':False,
  'prior_split_question_or_context_accessed':False,
  'dev200_manifest_sha256':base.sha(DEV200),'sealed300_manifest_sha256':base.sha(SEALED300),'natural400a_manifest_sha256':base.sha(NATURAL400A)}
 Path('/tmp/dccer_natural_confirm400b_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 audit=f'''# DCCER NATURAL_CONFIRM400_B密封确认集审计

- 状态：`SEALED_NATURAL_CONFIRM400_B_NOT_ACCESSED`。
- 规模：400题；QID Hash：`{manifest['qid_sha256']}`。
- 选择规则：排除全部历史集合、平衡DEV200、SEALED300、NATURAL400-A及其anchor组后，从剩余单例anchor组件按独立Seed Hash自然抽取；无操作配额。
- 与历史/DEV200/SEALED300/NATURAL400-A的QID重叠均为0；与全部先前集合的anchor组重叠为0。

## 密封政策

Manifest只包含QID、anchor组ID和`SEALED_NOT_ACCESSED`状态，不包含问题文本、操作类型、答案或证据。操作分布在Typed Planner v2方法与阈值冻结前不得打开。生成器对DEV200、SEALED300和NATURAL400-A的QID在访问原始问题/上下文前直接跳过。

## Gold边界

候选分组只访问非密封候选的QID、问题文本和候选context标题；`answer`、`evidences`、`supporting_facts`均不参与选择、排序或分组。没有按算法覆盖、Clean正确率、Reader答案或攻击结果筛选。

## 使用约束

该集合只能在v2算法、类型合同、阈值和Evaluator Hash冻结后一次性解封。任何基于B集结果的调整都必须另建后续测试集，B集不得再次称为独立确认。
'''
 Path('/tmp/dccer_natural_confirm400b_audit.md').write_text(audit)
 print(json.dumps({'count':400,'qid_sha256':manifest['qid_sha256'],'candidate_pool':len(candidates),'all_overlaps_zero':all(manifest[k]==0 for k in ('qid_overlap_historical','qid_overlap_dev200','qid_overlap_sealed300','qid_overlap_natural400a','anchor_group_overlap_all_prior'))},indent=2))
if __name__=='__main__':main()
