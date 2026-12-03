#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path('/home/wanghui/rag/hippoattack')
RAW = ROOT / 'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
SEED = 'dccer-typed-dependency-planning-v1-20261127'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def norm(value):
    return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',str(value)).encode('ascii','ignore').decode().lower()))


def anchors(row):
    question=norm(row['question']);qt=set(question.split());out=[]
    for title in row['context']['title']:
        title_norm=norm(title);tt=set(title_norm.split())
        if len(title_norm)>=3 and (title_norm in question or (len(tt)>=2 and len(tt & qt)/len(tt)>=.8)):
            out.append(title_norm)
    return sorted(set(out))


def operation(question):
    q=norm(question)
    if (re.match(r'^(?:are|were|do|did|is|was|does)\b',q) and
            any(x in q for x in (' same ',' both ',' originate ',' share '))):
        return 'BOOLEAN_COMPARISON'
    if any(x in q for x in (' earlier',' later',' first',' older',' younger',' before',' after')):
        return 'TEMPORAL_SELECTION_OR_COMPARISON'
    if any(x in q for x in (' more ',' less ',' greater ',' fewer ',' longer ',' shorter ',' higher ',' lower ')):
        return 'NUMERIC_SELECTION_OR_COMPARISON'
    if (q.startswith('which ') or q.startswith('who ')) and ' or ' in q:
        return 'ENTITY_SELECTION'
    if any(x in q for x in ('father','mother','grandfather','grandmother','parent','son','daughter','sibling','brother','sister','spouse','husband','wife','mother in law','father in law')):
        return 'COMPOSITIONAL_KINSHIP'
    return 'SINGLE_CHAIN_RELATION'


def qids_from_csv(path):
    if not path.exists():return set()
    with path.open(encoding='utf-8-sig') as f:
        return {row.get('qid','') for row in csv.DictReader(f) if row.get('qid')}


def load_exclusions():
    sources={}
    paths={
      'DEV50':ROOT/'runs/20261127_175154_dccer_priority_local_index/frozen_dev_qids.csv',
      'TEST200':ROOT/'runs/20261126_181649_dccer_goldblind_independent_e2e/e2e_cohort_manifest.csv',
      'BASELINE300':ROOT/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv',
      'DEV60':ROOT/'runs/20261124_143336_native_v2_candidate_generation_improvement/dev60_full_results.csv',
    }
    for name,path in paths.items():sources[name]=qids_from_csv(path)
    confirm=json.loads((ROOT/'runs/20261124_150553_sgdpc_confirm240_and_goldblind_protocol/confirm240_input_manifest.json').read_text())
    sources['CONFIRM240']={row['qid'] for row in confirm['rows']}
    holdout=json.loads((ROOT/'runs/20261126_091032_sgdpc_open_pattern_candidate_generation/new_holdout_split_manifest.json').read_text())
    sources['HOLDOUT100']=set(holdout['qids'])
    budget=json.loads((ROOT/'runs/20261126_105914_budget_conditioned_rag_integrity_research/budget_experiment_manifest.json').read_text())
    sources['BUDGET_COHORT']=set(budget['qids'])
    old=json.loads((ROOT/'runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/new_2wiki_split_manifest.json').read_text())
    sources['OLD_SPLIT_DEV']=set(old['dev_qids']);sources['OLD_SPLIT_TEST']=set(old['sealed_test_qids'])
    union=set().union(*sources.values())
    return sources,union


def main():
    sources,excluded=load_exclusions()
    rows=[];by_qid={};anchor_owner={};parent={};size={}
    def find(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]];x=parent[x]
        return x
    def union(a,b):
        a,b=find(a),find(b)
        if a==b:return
        if size[a]<size[b]:a,b=b,a
        parent[b]=a;size[a]+=size[b]
    for line in RAW.open():
        raw=json.loads(line)
        row={'qid':raw['id'],'question':raw['question'],'anchors':anchors(raw),'operation':operation(raw['question'])}
        rows.append(row);by_qid[row['qid']]=row;parent[row['qid']]=row['qid'];size[row['qid']]=1
        for anchor in row['anchors']:
            if anchor in anchor_owner:union(row['qid'],anchor_owner[anchor])
            else:anchor_owner[anchor]=row['qid']
    groups=defaultdict(list)
    for row in rows:groups[find(row['qid'])].append(row)
    historical_anchors={a for qid in excluded if qid in by_qid for a in by_qid[qid]['anchors']}
    eligible=[]
    historical_anchor_excluded=0;large_group_excluded=0
    for group in groups.values():
        if any(row['qid'] in excluded for row in group) or any(set(row['anchors']) & historical_anchors for row in group):
            historical_anchor_excluded+=len(group);continue
        # Use singleton anchor-components only. This is a predeclared leakage
        # control, not an outcome/label filter.
        if len(group)!=1:
            large_group_excluded+=len(group);continue
        row=group[0]
        row['anchor_group_id']=digest(row['anchors'])[:20]
        row['selection_rank']=hashlib.sha256(f'{SEED}|{row["qid"]}'.encode()).hexdigest()
        eligible.append(row)
    by_op=defaultdict(list)
    for row in eligible:by_op[row['operation']].append(row)
    for values in by_op.values():values.sort(key=lambda r:r['selection_rank'])
    # Balanced label-free development set: minimum 25 per operation where
    # available, then fill globally by deterministic hash to 200.
    dev=[];used=set()
    for op in sorted(by_op):
        for row in by_op[op][:25]:
            dev.append(row);used.add(row['qid'])
    remaining=sorted((r for r in eligible if r['qid'] not in used),key=lambda r:r['selection_rank'])
    dev.extend(remaining[:200-len(dev)]);dev=sorted(dev,key=lambda r:r['selection_rank'])
    used.update(r['qid'] for r in dev)
    sealed=sorted((r for r in eligible if r['qid'] not in used),key=lambda r:r['selection_rank'])[:300]
    if len(dev)!=200 or len(sealed)!=300:raise RuntimeError('insufficient split rows')
    if {r['qid'] for r in dev}&{r['qid'] for r in sealed}:raise RuntimeError('qid leakage')
    if set().union(*(set(r['anchors']) for r in dev)) & set().union(*(set(r['anchors']) for r in sealed)):
        raise RuntimeError('anchor leakage')
    dev_manifest={
      'status':'FROZEN_NEW_DEVELOPMENT_BEFORE_LABEL_ACCESS','schema':'dccer-typed-qdp-split-v1',
      'source':str(RAW),'source_sha256':sha(RAW),'seed':SEED,'selection_rule':'label-free question operation strata; singleton shared-anchor components; ascending SHA256(seed|qid)',
      'count':len(dev),'items':[{k:r[k] for k in ('qid','question','operation','anchors','anchor_group_id','selection_rank')} for r in dev],
      'operation_distribution':dict(Counter(r['operation'] for r in dev)),
      'runtime_gold_access':False,'answer_fields_read_for_selection':False,'supporting_facts_read_for_selection':False,
      'historical_exclusion_counts':{k:len(v) for k,v in sources.items()},'historical_exclusion_union':len(excluded),
      'historical_anchor_group_excluded_rows':historical_anchor_excluded,'non_singleton_anchor_group_excluded_rows':large_group_excluded,
    }
    dev_manifest['qid_sha256']=digest([r['qid'] for r in dev])
    sealed_manifest={
      'status':'SEALED_EVALUATION_NOT_ACCESSED','schema':'dccer-typed-qdp-split-v1','source_sha256':sha(RAW),'seed':SEED,
      'selection_rule':'remaining singleton anchor-components after frozen development; ascending SHA256(seed|qid); no labels/outcomes',
      'count':len(sealed),'items':[{'qid':r['qid'],'status':'SEALED_NOT_ACCESSED','anchor_group_id':r['anchor_group_id']} for r in sealed],
      'operation_distribution_hidden_until_method_freeze':True,'runtime_gold_access':False,'answer_fields_read_for_selection':False,
      'supporting_facts_read_for_selection':False,'qid_overlap_dev':0,'anchor_overlap_dev':0,
    }
    sealed_manifest['qid_sha256']=digest([r['qid'] for r in sealed])
    Path('/tmp/dccer_new_development_manifest.json').write_text(json.dumps(dev_manifest,ensure_ascii=False,indent=2)+'\n')
    Path('/tmp/dccer_sealed_manifest.json').write_text(json.dumps(sealed_manifest,ensure_ascii=False,indent=2)+'\n')
    lines=['# DCCER新开发/密封评价划分审计','',
      '- 状态：NEW_DEVELOPMENT已冻结；SEALED_EVALUATION仅记录QID与组ID，未读取问题操作分布或任何标签。',
      f'- 原始train：{len(rows):,}题；历史QID排除并集：{len(excluded)}。',
      f'- 与历史anchor组相连而排除：{historical_anchor_excluded:,}行；非单例anchor组排除：{large_group_excluded:,}行。',
      f'- NEW_DEVELOPMENT：{len(dev)}题，操作分布：{dict(Counter(r["operation"] for r in dev))}。',
      f'- SEALED_EVALUATION：{len(sealed)}题；与开发QID/anchor重叠均为0。','',
      '## 数据访问边界','',
      '划分器只读取`id`、`question`和十篇候选`context.title`，没有读取`answer`、`evidences`或`supporting_facts`。anchor组由问题中可匹配的上下文标题构造。任何与历史集合共享anchor的组整体排除；开发与密封集只从单例anchor组件中抽取，因此不存在跨集合的已识别anchor复用。','',
      '## 限制','',
      '单例anchor组件限制会偏向实体不重复的问题，因此这不是自然分布估计；开发集还做了基于问题文本的操作类型最低配额，用于算法研发。正式报告必须同时披露这一选择偏差。密封集按剩余组件Hash抽取，不按算法覆盖、Clean正确或攻击结果筛选。']
    Path('/tmp/dccer_split_audit.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'dev':len(dev),'sealed':len(sealed),'dev_ops':dev_manifest['operation_distribution'],'excluded':len(excluded),'eligible_singletons':len(eligible),'dev_hash':dev_manifest['qid_sha256'],'sealed_hash':sealed_manifest['qid_sha256']},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
