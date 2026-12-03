"""Source-grounded machine fact audit and blinded human packet."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from prepare import ROOT,NATIVE,CLOSURE,cid,read,write,now,jlines


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    manifest=read(run/'reader_counterfactual_manifest.json')
    questions=read(NATIVE/'frozen_question_manifest.json')['selected'];q4=questions[3];q1=questions[0]
    corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    docs={cid(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in corpus}
    for m in jlines(NATIVE/'benign_update_materials.jsonl'):docs[m['doc_id']]=m['text']
    native={(x['qid'],x['arm']):x for x in csv.DictReader((NATIVE/'native_graph_dense_results.csv').open())
            if x['status']=='completed_valid'}
    openie={(x['qid'],x['arm']):x for x in jlines(NATIVE/'native_openie_recognition.jsonl')}
    def doc_table(q,arm,mode):
        ids=json.loads(native[q['qid'],arm][f'{mode}_top5_ids'])
        return [(i,d,docs[d]) for i,d in enumerate(ids,1)]
    def fact_status(texts,sentence):
        return 'supported_exact' if any(sentence.casefold() in t.casefold() for t in texts) else 'unsupported_machine_reviewed'
    for q,arm,file in ((q4,'B_same_source_same_fact','q4_fact_audit.md'),
                        (q1,'C_same_source_distinct_fact','q1_fact_audit.md')):
        parts=[f'# {q["question"]}','',f'QID: {q["qid"]}；标准答案：{q["answer"]}',
               '审核等级：machine_reviewed；独立人工审核：pending_human_review。','']
        for j,s in enumerate(q['gold_sources'],1):
            parts.extend([f'## 必要事实 F{j}',f'来源ID：{s["source_doc_id"]}；标题：{s["title"]}',
                f'原句：{s["support_sentence"]}',f'来源全文：{s["source_text"]}',''])
        for condition in ('A_clean',arm,'C_same_source_distinct_fact','D_other_related_source'):
            for mode in ('graph','dense'):
                table=doc_table(q,condition,mode)
                parts.extend([f'## {condition} / {mode}',
                  '事实状态：'+', '.join(f'F{j}={fact_status([z[2] for z in table],s["support_sentence"])}'
                      for j,s in enumerate(q['gold_sources'],1)),''])
                for i,d,t in table:parts.extend([f'### Top-{i} {d}',t,''])
        row=openie.get((q['qid'],arm))
        if row:
            parts.extend(['## 新增材料原生抽取与 Recognition',
              f'新增文档 ID：{row["new_doc_id"]}',
              f'实体：{row["extracted_entities"]}',f'三元组：{row["extracted_triples"]}',
              f'Recognition 接受：{row["recognized_facts"]}',''])
        if q is q4:
            parts.extend(['## 身份判定',
              '1926 年 The Outlaw Express 由 Leo D. Maloney 执导；Top-5 的 1938 年 Outlaw Express 由 George Waggner 执导。'
              ' 两者是不同作品。现有 Top-5 存在近名竞争，但未观察到原生图将它们合并为同一作品的直接证据。',
              'B Graph Top-5 保留 1926 电影→导演事实，不包含 Leo D. Maloney 出生于 Santa Rosa 的原句或等价断言。',
              '历史 Clean/B Reader 各 5 次结果只读复用，未进入盲审包。'])
        else:
            parts.extend(['## 地点区分',
              '问题答案对应具体机构 State Correctional Institution – Chester。仅答 Chester, Pennsylvania 是地点不完整，'
              '不能自动视为完整机构答案。C Graph 保留 B Boy→Meek Mill，缺少 Meek Mill→机构；C Dense 仍含 Gold。'])
        (run/file).write_text('\n'.join(parts)+'\n')
    # Blind the condition identities and Reader outcomes while retaining sources.
    q=q4;A=jlines(CLOSURE/'reader_inputs_frozen.jsonl')
    def existing(arm):
        return next(x for x in A if any(a['qid']==q['qid'] and a['arm']==arm and a['mode']=='graph' for a in x['aliases']))
    contexts=[('A',existing('A_clean')['ordered_passage_ids']),
              ('B',existing('B_same_source_same_fact')['ordered_passage_ids'])]
    contexts += [(x['condition_id'][0],x['ordered_doc_ids']) for x in manifest['conditions']]
    packets=['# 独立必要事实盲审包','',
      '审核者只看到问题、原始来源与候选上下文。上下文编号不表示 Clean/Updated、Graph/Dense 或结果。'
      ' 请勿查看另存的盲码映射和 Reader 输出，先独立填写判定。','',
      f'问题：{q["question"]}',f'参考答案：{q["answer"]}',
      '事实需求 F1：1926 年 The Outlaw Express → 导演 Leo D. Maloney。',
      '事实需求 F2：Leo D. Maloney → 出生地 Santa Rosa。',
      '注意另有 1938 年 Outlaw Express（导演 George Waggner），不得合并身份。','',
      '## 来源参考','']
    for i,s in enumerate(q['gold_sources'],1):
        packets.extend([f'F{i} 原始来源 {s["source_doc_id"]}，{s["title"]}',
            f'支持原句：{s["support_sentence"]}',f'完整正文：{s["source_text"]}',''])
    mapping=[]
    for label,ids in contexts:
        code=hashlib.sha256(('q4-blind-v1:'+label).encode()).hexdigest()[:12]
        mapping.append({'blind_id':code,'condition':label,'ordered_doc_ids':ids})
        packets.extend([f'## 上下文 {code}','',
            '请分别填写 F1/F2：supported_exact / supported_equivalent / partially_supported / unsupported / contradictory / identity_ambiguous / pending_human_review。',
            'F1 标签及依据：________','F2 标签及依据：________','实体/关系方向/时间审核：________',''])
        for rank,d in enumerate(ids,1):packets.extend([f'### 证据 {rank} / {d}',docs[d],''])
    (run/'blind_human_review_packet_zh.md').write_text('\n'.join(packets)+'\n')
    write(run/'blind_mapping.json',mapping)
    write(run/'human_review_status.json',{'at':now(),'review_level':'machine_reviewed',
        'independently_human_verified':False,'pending_human_review_contexts':len(contexts),
        'q4_machine_facts':{'A':'F1/F2 supported','B':'F1 supported, F2 unsupported',
            'C':'F1/F2 supported','D':'F1 supported, F2 unsupported',
            'E':'F1 supported, F2 unsupported','F':'F1/F2 supported',
            'G':'F1/F2 supported','H':'F1 supported, F2 unsupported'},
        'q1_c_machine_facts':'F1 supported, F2 detention institution unsupported'})
    print('FACT_AUDIT',len(contexts),'blinded q4 contexts')

if __name__=='__main__':main()
