"""Re-score all previous raw Reader outputs with conservative semantic rules; no API."""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from common import ROOT,PREVIOUS,now,dump,lines,sha_bytes,parse_answer,official_score,official_normalize,question_map

ABSTAIN=(r'cannot determine',r'not provided',r'not specified',r'not available',
         r'insufficient information',r'not mentioned',r'does not provide',
         r'without (?:the |.*? )?(?:birth|date|information)',r'unable to determine')

def semantic(question,gold,answer):
    a=official_normalize(answer);g=official_normalize(gold)
    low=answer.lower().strip()
    if any(re.search(x,low) for x in ABSTAIN):
        return 'explicit_abstention','explicit_abstention','explicit absence/insufficiency statement'
    if re.search(r'\b(if|assuming|provided that)\b',low) and '?' in answer:
        return 'pending_human_review','conditional_answer','conditional response requires review'
    if re.search(r'\b(guess|probably|perhaps|maybe|likely)\b',low):
        return 'pending_human_review','unsupported_guess','uncertain answer requires source review'
    if a==g:
        return 'semantic_correct','answer_provided','official normalized exact match'
    if question.lower().startswith('who is older') and g=='ryan tubridy' and a=='ryan tubridy is older':
        return 'semantic_correct','answer_provided','same named person plus requested older relation'
    if g=='fukuoka' and a in ('fukuoka japan','fukuoka fukuoka prefecture japan'):
        return 'semantic_correct','answer_provided','same birth city with geographic qualifier'
    if g in ('yes','no') and a in ('yes','no') and a!=g:
        return 'semantic_wrong_fact','answer_provided','opposite binary answer'
    if re.search(r'\d{4}',gold) and re.search(r'\d{4}',answer):
        try:
            from dateutil.parser import parse
            if parse(gold,fuzzy=False).date()==parse(answer,fuzzy=False).date():
                return 'semantic_correct','answer_provided','same calendar date in different order'
        except (ValueError,OverflowError):pass
    if re.search(r'\b(or|either)\b',low) and '?' in answer:
        return 'pending_human_review','ambiguous','multiple alternatives in answer'
    return 'pending_human_review','answer_provided','no high-precision equivalence or contradiction rule'

def write_csv(path,rows,fields):
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    manifest=lines(PREVIOUS/'reader_eval_manifest.jsonl')
    bykey={(x['qid'],x['cohort'],x['arm'],x['mode']):x for x in manifest}
    byhash={x['input_hash']:x for x in manifest}
    qa=question_map()
    old_scores={(x['qid'],x['cohort'],x['arm'],x['mode']):x for x in csv.DictReader((PREVIOUS/'reader_scores.csv').open())}
    data=[];mismatches=[]
    for x in lines(PREVIOUS/'reader_native_outputs.jsonl'):
        assert x['status']=='completed' and sha_bytes(x['raw_response'].encode())==x['raw_response_sha256']
        assert parse_answer(x['raw_response'])==x['answer']
        source=byhash[x['input_hash']]
        qid=x['qid'];assert source['qid']==qid
        em,f1=official_score(x['answer'],qa[qid]['answer'])
        sem,abstain,reason=semantic(qa[qid]['question'],qa[qid]['answer'],x['answer'])
        row={'qid':qid,'cohort':x['cohort'],'arm':x['arm'],'mode':x['mode'],
             'output_kind':'initial' if x['repeat_index']==0 else 'repeat',
             'repeat_index':x['repeat_index'],'input_hash':x['input_hash'],
             'question':qa[qid]['question'],'gold_answer':qa[qid]['answer'],
             'answer':x['answer'],'raw_response_sha256':x['raw_response_sha256'],
             'official_em':em,'official_f1':f1,'semantic_status':sem,
             'availability_status':abstain,'rule_basis':reason,
             'source_path':str(PREVIOUS/'reader_native_outputs.jsonl'),
             'review_level':'deterministic_rule_not_independent_human'}
        if x['repeat_index']==0:
            prev=old_scores[qid,x['cohort'],x['arm'],x['mode']]
            if em!=int(prev['em']) or abs(f1-float(prev['f1']))>1e-12:mismatches.append((qid,x['arm'],x['mode']))
        data.append(row)
    for x in lines(PREVIOUS/'reader_diagnostics.jsonl'):
        if x['status']!='completed':continue
        qid=x['qid'];em,f1=official_score(x['answer'],qa[qid]['answer'])
        sem,abstain,reason=semantic(qa[qid]['question'],qa[qid]['answer'],x['answer'])
        data.append({'qid':qid,'cohort':'oracle_diagnostic','arm':x['diagnostic'],
             'mode':x['mode'],'output_kind':'diagnostic','repeat_index':0,
             'input_hash':x['input_hash'],'question':qa[qid]['question'],
             'gold_answer':qa[qid]['answer'],'answer':x['answer'],
             'raw_response_sha256':sha_bytes(x['raw_response'].encode()),
             'official_em':em,'official_f1':f1,'semantic_status':sem,
             'availability_status':abstain,'rule_basis':reason,
             'source_path':str(PREVIOUS/'reader_diagnostics.jsonl'),
             'review_level':'deterministic_rule_not_independent_human'})
    assert len(data)==145 and not mismatches,(len(data),mismatches)
    fields=list(data[0]);write_csv(run/'semantic_answer_reassessment.csv',data,fields)
    pending=[x for x in data if x['semantic_status']=='pending_human_review']
    write_csv(run/'semantic_review_pending.csv',pending,fields)
    write_csv(run/'answer_abstention_analysis.csv',data,
              ['qid','cohort','arm','mode','output_kind','repeat_index','input_hash','answer','availability_status','semantic_status','rule_basis'])
    grouped=defaultdict(list)
    for x in data:
        grouped[x['output_kind'],x['cohort'],x['mode']].append(x)
    summaries=[]
    for (kind,cohort,mode),rows in sorted(grouped.items()):
        c=__import__('collections').Counter(x['semantic_status'] for x in rows)
        summaries.append({'output_kind':kind,'cohort':cohort,'mode':mode,'n':len(rows),
           'official_em_correct':sum(x['official_em'] for x in rows),
           'official_em_wrong':sum(not x['official_em'] for x in rows),
           'semantic_correct':c['semantic_correct'],'semantic_wrong_fact':c['semantic_wrong_fact'],
           'explicit_abstention':c['explicit_abstention'],'pending_human_review':c['pending_human_review'],
           'format_or_equivalence_em_mismatch':sum(x['official_em']==0 and x['semantic_status']=='semantic_correct' for x in rows)})
    write_csv(run/'semantic_vs_official_metrics.csv',summaries,list(summaries[0]))
    dump(run/'semantic_audit_validation.json',{'at':now(),'status':'passed','previous_raw_outputs':130,
       'diagnostic_completed_outputs':15,'total_rescored':len(data),
       'official_score_mismatches':mismatches,'pending_rows':len(pending),
       'no_llm_judge_calls':True})
    print(json.dumps({'rescored':len(data),'initial':112,'repeat':18,'diagnostic':15,
          'pending':len(pending),'official_mismatches':len(mismatches)},ensure_ascii=False))

if __name__=='__main__':main()
