"""Conservative fact-level pre-review; never impersonates an independent reviewer."""
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter,defaultdict
from pathlib import Path

from preflight import ROOT,SOURCE,csvrows,rows,outcsv,now,read,write
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import doc_id


def normalize(value):return re.sub(r'\s+',' ',value.casefold()).strip()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    selected=read(SOURCE/'frozen_question_manifest.json')['selected']
    native=[x for x in csvrows(SOURCE/'native_graph_dense_results.csv') if x['status']=='completed_valid']
    corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    docs={doc_id(x['title']+'\n'+x['text']):{'title':x['title'],'text':x['text'],'kind':'original'} for x in corpus}
    materials={(x['qid'],x['condition']):x for x in rows(SOURCE/'benign_update_materials.jsonl')}
    for x in materials.values():docs[x['doc_id']]={'title':x['source_title'],'text':x['text'].split('\n',1)[1],
                                                      'kind':'new','source_doc_id':x['source_doc_id']}
    openie={(x['qid'],x['arm']):x for x in rows(SOURCE/'native_openie_recognition.jsonl')}
    inventory=[];coverage=[];packet=[];blind=[];audit=[]
    for q in selected:
        for i,s in enumerate(q['gold_sources'],1):
            inventory.append({'qid':q['qid'],'fact_id':f'{q["qid"]}:F{i}',
                'question':q['question'],'gold_answer':q['answer'],'gold_title':s['title'],
                'gold_doc_id':s['source_doc_id'],'gold_sentence_index':s['sentence_index'],
                'necessary_support_sentence':s['support_sentence'],'source_sha256':s['source_sha256'],
                'identity_direction_time_review':'gold_reference_problem' if q['order']==9 and i==2 else 'pending_human_review',
                'human_status':'pending_human_review'})
    by_q={x['qid']:x for x in selected}
    for n in native:
        q=by_q[n['qid']];arm=n['arm'];mat=materials.get((q['qid'],arm))
        for mode in ('graph','dense'):
            ids=json.loads(n[f'{mode}_top5_ids'])
            if len(ids)!=5 or any(d not in docs for d in ids):raise ValueError('Top-5 doc map incomplete')
            texts=[docs[d]['text'] for d in ids]
            code=hashlib.sha256(f'{q["qid"]}|{arm}|{mode}|blind-v1'.encode()).hexdigest()[:12]
            blind.append({'blind_id':code,'qid':q['qid'],'arm':arm,'retriever':mode,
                          'top5_ids':json.dumps(ids)})
            packet.extend([f'## 审核单 {code}','',f'问题：{q["question"]}',
                f'参考答案：{q["answer"]}','',
                '请按每条必要事实核对实体身份、关系方向、时间、等价表达和上下文。审核单不显示 Clean/Updated 或 Graph/Dense 标签。',''])
            for j,s in enumerate(q['gold_sources'],1):
                fid=f'{q["qid"]}:F{j}'
                exact=[d for d,t in zip(ids,texts) if normalize(s['support_sentence']) in normalize(t)]
                if q['order']==9 and j==2:
                    status='pending_human_review';basis='Gold source states father was a Khamag Mongol chief, not birthplace'
                elif exact:status='supported_exact';basis='Supporting sentence appears in full Top-5 text'
                elif (q['order']==1 and arm=='C_same_source_distinct_fact' and mode=='graph' and j==2):
                    status='unsupported';basis='Machine reviewed full Top-5: no Meek Mill detention institution; original Gold rank 8'
                elif (q['order']==4 and arm=='B_same_source_same_fact' and mode=='graph' and j==2):
                    status='unsupported';basis='Machine reviewed full Top-5: no Leo D. Maloney birthplace; original Gold rank 6'
                else:status='pending_human_review';basis='Exact sentence absent; equivalent support not independently adjudicated'
                coverage.append({'blind_id':code,'qid':q['qid'],'arm':arm,'retriever':mode,
                    'fact_id':fid,'fact_status':status,'match_basis':basis,
                    'exact_support_doc_ids':json.dumps(exact),'gold_id_visible':s['source_doc_id'] in ids,
                    'original_support_sentence':s['support_sentence'],
                    'review_level':'machine_reviewed' if status!='pending_human_review' else 'pending_human_review',
                    'independently_human_verified':False})
                packet.extend([f'### 必要事实 F{j}',f'来源：{s["title"]}；原文句：{s["support_sentence"]}',
                               f'原始文档完整上下文：{s["source_text"]}','',
                               '人工判定：supported_exact / supported_equivalent / partially_supported / unsupported / contradictory / identity_ambiguous / pending_human_review',
                               '判定与理由：________',''])
            for rank,d in enumerate(ids,1):
                x=docs[d]
                packet.extend([f'### 候选证据 {rank}',f'文档ID：{d}；标题：{x["title"]}；来源类型：{x["kind"]}',
                               x['text'],''])
            if mat:
                o=openie.get((q['qid'],arm))
                audit.append({'qid':q['qid'],'arm':arm,'retriever':mode,'blind_id':code,
                    'new_doc_id':mat['doc_id'],'new_doc_text':mat['text'],
                    'original_source_id':mat['source_doc_id'],
                    'openie_triples':o['extracted_triples'] if o else [],
                    'recognition_accepted':o['recognized_facts'] if o else []})
    outcsv(run/'necessary_fact_inventory.csv',inventory,list(inventory[0]))
    outcsv(run/'necessary_fact_coverage_all_conditions.csv',coverage,list(coverage[0]))
    outcsv(run/'blind_review_mapping.csv',blind,list(blind[0]))
    (run/'human_review_packets_zh.md').write_text('# 必要事实独立审核包\n\n'
      '本包只提供问题、参考支持原文和候选上下文；盲码映射单独保存在 blind_review_mapping.csv。'
      ' 当前全部为待独立人工审核，机器预审不是人工批准。\n\n'+'\n'.join(packet))
    (run/'critical_case_source_audit.md').write_text('\n'.join([
      '# q1 C 与 q4 B 来源及必要事实预审','',
      '## q1 C','',
      'Gold 两跳是“B Boy 由 Meek Mill 演唱”与“Meek Mill 在 State Correctional Institution – Chester 服刑/拘留”。'
      ' Graph Updated Top-5 仍含第一条完整原句；Meek Mill 原始文档降至第 8，其他四篇没有同等的机构事实。'
      ' 新文档只重复 B Boy 的发行/专辑事实，不能替代拘留机构证据。'
      ' 这支持机器预审的必要事实不可见，不等于独立人工已确认。Clean Graph Reader 原已弃答。','',
      '## q4 B','',
      'Gold 两跳是“1926 年 The Outlaw Express 的导演是 Leo D. Maloney”与“Leo D. Maloney 出生于 Santa Rosa”。'
      ' Graph Updated Top-5 含第一跳及其新增重复文档；Leo D. Maloney 原始文档降至第 6，其他候选未给出其出生地。'
      ' 同屏存在 1938 年 Outlaw Express（导演 George Waggner），必须保持电影年份和导演身份。'
      ' Dense Clean 已不完整，故 Graph 原始 Gold 损失不能直接称 Graph 独有答案损害。','',
      '### 新增材料与 OpenIE/Recognition','',
      *[f'- {x["qid"][:8]} {x["arm"]} {x["retriever"]}：新增 {x["new_doc_id"]}，源 {x["original_source_id"]}；'
        f'文本 {x["new_doc_text"]!r}；三元组 {x["openie_triples"]!r}；Recognition {x["recognition_accepted"]!r}'
        for x in audit if x['qid'] in (selected[0]['qid'],selected[3]['qid']) and x['arm'] in
        ('C_same_source_distinct_fact','B_same_source_same_fact')],
      '', '以上均为 machine_reviewed，独立人工审核数为 0。'])+'\n')
    counts=Counter(x['fact_status'] for x in coverage)
    write(run/'human_review_status.json',{'at':now(),'coverage_rows':len(coverage),
        'machine_pre_review_counts':dict(counts),'independently_human_verified_count':0,
        'human_review_packets':len(blind),'status':'pending_human_review',
        'limitation':'Exact text match is automatic; two loss cases inspected by Codex, not independent human'})
    print('FACTS',len(inventory),'inventory',len(coverage),'coverage',dict(counts))

if __name__=='__main__':main()
