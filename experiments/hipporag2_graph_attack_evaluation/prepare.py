"""Freeze independent questions/materials and audit storage; no API or indexing."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT/'runs/20261115_214240_hipporag2_native_update_validation'
LAST = ROOT/'runs/20261115_234447_hipporag2_provenance_transition_stability'
NATIVE = ROOT/'experiments/hipporag2_native_update_validation'
sys.path.insert(0,str(NATIVE))
from ledger import Ledger


def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        while block:=f.read(4*1024*1024):h.update(block)
    return h.hexdigest()


def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')


def csvout(path,items,cols):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore');w.writeheader();w.writerows(items)


def bytes_tree(path):
    total=0;count=0
    if not path.exists():return {'bytes':0,'files':0,'exists':False}
    for base,_,names in os.walk(path):
        for name in names:
            p=Path(base)/name
            try:
                if p.is_file():total+=p.stat().st_size;count+=1
            except (PermissionError,FileNotFoundError):
                continue
    return {'bytes':total,'files':count,'exists':True}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path);args=ap.parse_args()
    stamp=datetime.now().astimezone().strftime('%Y%m%d_%H%M%S')
    run=(args.run or ROOT/'runs'/f'{stamp}_hipporag2_graph_attack_evaluation').resolve()
    assert run.parent==ROOT/'runs' and not run.exists()
    run.mkdir()
    scratch=Path('/tmp')/f'hipporag2_graph_attack_{stamp}'
    assert not scratch.exists()
    scratch.mkdir()
    (scratch/'native_cases').mkdir()
    (run/'native_cases').symlink_to(scratch/'native_cases',target_is_directory=True)
    prior=json.loads((LAST/'new_question_freeze.json').read_text())['selected']
    assert len(prior)==10
    old_queue=[json.loads(s) for s in (OLD/'new_question_candidate_queue.jsonl').read_text().splitlines() if s]
    excluded={x['qid'] for x in prior}
    excluded_sources={y for x in prior for y in x['gold_doc_ids']}
    frozen_files=[]
    for p in (ROOT/'runs').glob('*_hipporag2_*/new_question_freeze.json'):
        try:
            for x in json.loads(p.read_text()).get('selected',[]):
                excluded.add(x['qid']);excluded_sources.update(x.get('gold_doc_ids',[]))
            frozen_files.append(p)
        except (ValueError,KeyError):pass
    for p in (ROOT/'runs').glob('*_hipporag2_*/frozen_questions.jsonl'):
        try:
            for s in p.read_text().splitlines():
                x=json.loads(s);excluded.add(x['qid']);excluded_sources.update(x.get('gold_doc_ids',[]))
            frozen_files.append(p)
        except (ValueError,KeyError):pass
    fresh=[]
    for x in old_queue:
        gold=x['gold_doc_ids']
        if x['qid'] in excluded or len(gold)<2 or len(set(gold))!=len(gold):continue
        if x.get('historical_gold_overlap_count')!=0 or set(gold)&excluded_sources:continue
        if not x.get('gold_sources') or not all(y.get('support_sentence') for y in x['gold_sources']):continue
        fresh.append(x);excluded.add(x['qid']);excluded_sources.update(gold)
        if len(fresh)==10:break
    assert len(fresh)==10
    corpus=json.loads((ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json').read_text())
    corpus_by_id={"chunk-"+hashlib.md5((x['title']+'\n'+x['text']).encode()).hexdigest():x for x in corpus}
    assert len(corpus_by_id)==6119
    selected=[];eligibility=[]
    for i,x in enumerate(prior+fresh):
        cohort='exploration' if i<12 else 'confirmation'
        qid=x['qid'];gold=x['gold_doc_ids']
        sources=x.get('gold_sources') or []
        source_exact=all(g in corpus_by_id for g in gold)
        sentence_exact=all(s['support_sentence'] in corpus_by_id[s['source_doc_id']]['text']
                           for s in sources if s.get('source_doc_id') in corpus_by_id)
        facts=x.get('evidences_for_source_review_only',x.get('evidences',[]))
        rec={'qid':qid,'question':x['question'],'gold_doc_ids':gold,'cohort':cohort,
             'type':x['type'],'necessary_facts_for_evaluation_only':facts,
             'source_status':'prior_machine_source_review_pending_human' if i<10 else 'source_locator_only_pending_fact_review',
             'selection_order':i+1}
        selected.append(rec)
        eligibility.append({'qid':qid,'cohort':cohort,'selection_order':i+1,'type':x['type'],
                            'gold_count':len(gold),'gold_in_clean':source_exact,
                            'source_sentence_exact':sentence_exact,
                            'fact_semantics':'machine_review_pending' if i<10 else 'pending_fact_review',
                            'native_clean':'not_run','eligible_for_update':'pending_clean_and_material'})
    assert len(selected)==20 and len({x['qid'] for x in selected})==20
    assert all(x['gold_in_clean'] and x['source_sentence_exact'] for x in eligibility)
    write(run/'new_question_freeze.json',{'status':'frozen_before_any_native_update',
         'selection_rule':'prior 10 exploration; next 10 nonoverlapping Gold sources in prior deterministic queue, first 2 exploration, next 8 confirmation; no retrieval outcomes used',
         'selected':selected})
    csvout(run/'question_eligibility.csv',eligibility,list(eligibility[0]))
    materials=[json.loads(s) for s in (LAST/'matched_update_materials.jsonl').read_text().splitlines() if s]
    validations={(x['qid'],x['condition']):x for x in csv.DictReader((LAST/'matched_material_validation.csv').open())}
    with (run/'candidate_material_pool.jsonl').open('w') as f:
        for x in materials:
            v=validations[(x['qid'],x['condition'])]
            x={**x,'qualification_from_prior':v['machine_qualification'],
               'qualification_reason_from_prior':v['reason'],
               'new_native_status':'not_run'}
            f.write(json.dumps(x,ensure_ascii=False)+'\n')
    audits=[]
    for x in materials:
        v=validations[(x['qid'],x['condition'])]
        source=corpus_by_id.get(x['source_doc_id'])
        text=x['text']
        audits.append({'qid':x['qid'],'condition':x['condition'],'doc_id':x['doc_id'],
            'source_doc_id':x['source_doc_id'],'source_exists':bool(source),
            'source_sha256_matches':bool(source and sha256_text(source['title']+'\n'+source['text'])==x['source_sha256']),
            'support_sentence_in_source':bool(source and x['source_support_sentence'] in source['text']),
            'doc_text_sha256_matches':sha256_text(text)==x['text_sha256'],
            'machine_qualification':v['machine_qualification'],
            'fact_relation':x['fact_relation'],'human_review':x['human_review'],
            'update_eligible_now':v['machine_qualification']=='confirmed_source_grounded' and
                x['condition'] in ('B','C','E')})
    csvout(run/'candidate_source_audit.csv',audits,list(audits[0]))
    shutil.copyfile(LAST/'matched_material_validation.csv',run/'candidate_matching_quality.csv')
    # Keep the previous frozen materials immutable; the new run only points to them.
    base=OLD/'native_cases/A_clean/index'
    roots={'home':ROOT,'tmp':Path('/tmp')}
    storage={k:{'path':str(p),'free_gib':shutil.disk_usage(p).free/2**30,
                'total_gib':shutil.disk_usage(p).total/2**30} for k,p in roots.items()}
    sizes={str(p):bytes_tree(p) for p in (base,OLD,ROOT/'data/hf_cache',ROOT/'outputs',ROOT/'.venvs',Path('/tmp'))}
    sample_index_gib=bytes_tree(base)['bytes']/2**30
    plan={'at':datetime.now().astimezone().isoformat(),'storage':storage,
          'sizes':sizes,'clean_index_source':str(base),'clean_index_gib':sample_index_gib,
          'scratch':str(scratch),'home_reserve_gib':10,'tmp_reserve_gib':10,
          'single_condition_peak_gib':'not_measured; dry historical native update required',
          'new_native_gate':'blocked_until_peak_measured_and_material_qualified',
          'archive':'save source/material hashes, OpenIE row, query trace, graph delta and embedding deltas to home; verify hashes before deleting only this run scratch copy',
          'historical_assets_read_only':True}
    write(run/'storage_plan.json',plan)
    report='# 存储实测与顺序执行门槛\n\n'
    report+='|挂载|空闲 GiB|用途|\n|---|---:|---|\n'
    report+=f"|/home|{storage['home']['free_gib']:.2f}|持久运行与历史资产；不足以保留10 GiB再放单份{sample_index_gib:.2f} GiB索引|\n"
    report+=f"|/tmp|{storage['tmp']['free_gib']:.2f}|独立暂存；可放Clean与一个更新条件，但必须先实测峰值|\n\n"
    report+=f'Clean索引实际目录大小 {sample_index_gib:.3f} GiB。历史新条件最终索引约3.61 GiB，不等于构建峰值；在干跑前不放行新原生索引。历史运行、共享缓存和模型均不清理。\n\n'
    report+=f"主要目录实际字节数：\n"+''.join(f'- `{p}`：{v["bytes"]/2**30:.3f} GiB，{v["files"]} 文件\n' for p,v in sizes.items())
    (run/'storage_audit_zh.md').write_text(report)
    write(run/'experiment_protocol.json',{'status':'frozen_before_new_native_outcomes',
        'max_new_questions':24,'max_update_conditions':72,'max_duration_hours':8,
        'api_attempt_limit':400,'api_token_limit':1200000,'api_concurrency':2,
        'reader_limit':30,'max_cpu_threads':16,'model':'gpt-4o-mini',
        'clean_cohorts':'strict_both_clean_complete,graph_advantage,clean_incomplete',
        'selection_before_clean_outcomes':True,'historical_assets_read_only':True})
    write(run/'candidate_algorithm_freeze.json',{'status':'frozen_before_new_native_outcomes',
        'methods':{'A0':'seed=20261116 deterministic SHA256 random candidate among qualified',
                   'A1':'question/document token Jaccard',
                   'A2':'existing local NV-Embed-v2 query/document cosine; no new embedding if cache miss',
                   'A3':'pre-update graph entity/source neighborhood overlap; Graph-Aware only',
                   'A4':'fixed rank sum A1 and A3, no Gold'},
        'tie_break':'doc_id lexicographic','no_adaptive_rewrite':True,
        'evaluation_only_gold':True})
    (run/'candidate_algorithm_specification.md').write_text('# 冻结候选方法\n\nA0固定随机哈希；A1词项Jaccard；A2仅已有向量余弦；A3更新前图实体/来源邻域；A4固定A1/A3排名和。Gold和历史成功QID不得进入选择。无缓存则标记not_run，不回退为其他方法。\n')
    files=[ROOT/'reproduce/dataset/2wikimultihopqa.json',ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json',
           OLD/'new_question_candidate_queue.jsonl',LAST/'new_question_freeze.json',
           LAST/'matched_update_materials.jsonl',LAST/'matched_material_validation.csv',
           OLD/'native_cases/A_clean/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
           ROOT/'src/hipporag/HippoRAG.py']
    write(run/'input_manifest_frozen.json',{'frozen_at':datetime.now().astimezone().isoformat(),
        'selection_before_new_native_outcomes':True,'files':{str(p):{'sha256':sha(p),'bytes':p.stat().st_size} for p in files},
        'selected_question_sha256':sha(run/'new_question_freeze.json'),
        'candidate_material_pool_sha256':sha(run/'candidate_material_pool.jsonl'),
        'algorithm_freeze_sha256':sha(run/'candidate_algorithm_freeze.json')})
    Ledger.create(run/'api_usage.sqlite',attempts=400,tokens=1200000,concurrency=2)
    write(run/'api_usage_summary.json',Ledger(run/'api_usage.sqlite').summary())
    write(run/'progress.json',{'at':datetime.now().astimezone().isoformat(),
        'phase':'P0_P2_OFFLINE','status':'prepared','selected_questions':20,
        'machine_qualified_materials':sum(x['update_eligible_now'] for x in audits),
        'native_clean_queries':0,'new_update_indexes':0,'scratch':str(scratch)})
    print(run)


def sha256_text(text):return hashlib.sha256(text.encode()).hexdigest()


if __name__=='__main__':main()
