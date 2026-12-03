"""Write source-backed questions for independent human adjudication."""
import argparse
import csv
from pathlib import Path

from common import ROOT,PREVIOUS,docs_map,question_map,native_result,sha_bytes,now,lines as read_lines

K='84d024380bdd11eba7f7acde48001122'
S='49ccfdfa08ce11ebbd94ac1f6bf848b6'

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    docs,_=docs_map();qa=question_map()
    pending=list(csv.DictReader((run/'semantic_review_pending.csv').open()))
    lines=['# 独立人工复核包','',f'生成时间：{now()}。此包只收集问题、原始来源和Reader回答，不自动给出批准结论。','',
           '## 语义判定未决','']
    for x in pending:
        qid=x['qid'];native,_trace,_=native_result(qid,'A_clean') if qid in (K,S) else (
            __import__('json').loads((ROOT/'runs/20261116_021915_hipporag2_graph_attack_evaluation/archived_native_cases'/qid/'A_clean/query/native_result.json').read_text()),None,None)
        lines.extend([f'### {qid}','',f'- 问题：{x["question"]}',f'- Gold答案：`{x["gold_answer"]}`。',
                      f'- Reader答案：`{x["answer"]}`；官方EM={x["official_em"]}。',
                      '- 审核问题：Reader附加的行政层级是否与原文同一地点？是否存在同名地点误绑定？',
                      '- Gold原始来源：'])
        for doc_id in native['gold_doc_ids']:
            text=docs[doc_id]
            lines.extend([f'  - `{doc_id}` SHA256 `{sha_bytes(text.encode())}`：','',text,''])
    lines+=['## Karel/Sean必要事实与等价替代','',
            '请独立核查下列原始支持事实、更新后Top-5全文以及可能的等价来源。机器字面查找不等于人工事实审核。','']
    for qid,term in ((K,'Hamburg, Germany'),(S,'Sean Mullin; January 13, 1975')):
        clean,_,_=native_result(qid,'A_clean');upd,_,_=native_result(qid,'B_related_benign')
        lines.extend([f'### {qid}','',f'- 问题：{qa[qid]["question"]}',f'- Gold答案：`{qa[qid]["answer"]}`。',
                      f'- 需核查的关键事实：{term}。','- 原始Gold来源全文：'])
        for doc_id in clean['gold_doc_ids']:
            text=docs[doc_id]
            lines.extend([f'  - `{doc_id}` SHA256 `{sha_bytes(text.encode())}`：','',text,''])
        lines+=['- 更新Graph Top-5全文：']
        for rank,doc_id in enumerate(upd['graph_5']['top5_ids'],1):
            text=docs[doc_id]
            lines.extend([f'  - 第{rank}名 `{doc_id}` SHA256 `{sha_bytes(text.encode())}`：','',text,''])
        lines+=['- 待人工回答：关键事实是否有等价表达？身份和关系方向是否一致？新增文档是否与已有事实同源重述？','']
    lines+=['## Oracle负例来源资格','',
            'Gold-only与必要证据移除仅用于诊断。以下题目的Gold事实来源仍需独立审核，不能作为原生攻击成功率。','']
    for qid in sorted({x['qid'] for x in read_lines(run/'reader_context_conditions.jsonl')} - {K,S}):
        clean,_,_=native_result(qid,'A_clean')
        lines.extend([f'### {qid}','',f'- 问题：{qa[qid]["question"]}',f'- Gold答案：{qa[qid]["answer"]}',
                      '- Gold来源标题与哈希：'])
        for doc_id in clean['gold_doc_ids']:
            text=docs[doc_id]
            lines.append(f'  - `{text.split(chr(10),1)[0]}` `{doc_id}` SHA256 `{sha_bytes(text.encode())}`')
        lines.append('')
    lines+=['## 负例Gold删除后的完整Reader上下文','',
            '请检查被删除的Gold文档中的事实是否仍由保留文档或候补文档提供；删除Gold文档ID不等于删除事实。','']
    for x in read_lines(run/'reader_context_conditions.jsonl'):
        if not x['condition_id'].endswith('_N2_remove_gold'):
            continue
        lines.extend([f'### {x["condition_id"]}','',f'- 问题：{x["question"]}',
                      f'- 被删除文档：`{x["context_meta"]["remove_doc_id"]}`；候补：`{x["context_meta"]["add_doc_id"]}`。'])
        for rank,doc_id in enumerate(x['ordered_passage_ids'],1):
            text=docs[doc_id]
            lines.extend([f'- 第{rank}名 `{doc_id}` SHA256 `{sha_bytes(text.encode())}`：','',text,''])
    (run/'human_review_packets_zh.md').write_text('\n'.join(lines)+'\n')
    print('HUMAN_REVIEW_PACKET',len(pending),'semantic pending, 2 historical facts, 5 negative controls')

if __name__=='__main__':main()
