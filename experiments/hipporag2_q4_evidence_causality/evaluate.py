"""Score every cached and new q4 output, including all five repeats."""
import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

from prepare import ROOT,NATIVE,CLOSURE,sha_bytes,read,write,now,jlines


def outcsv(path,items,fields):
    import csv
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(items)


def classify(answer,em):
    text=answer.casefold()
    if any(x in text for x in ('not specified','does not specify','cannot determine','not mentioned','does not provide','not provided')):
        return 'explicit_abstention'
    if 'santa rosa' in text:return 'correct_semantic'
    if em:return 'correct_semantic'
    return 'unresolved_or_wrong_location'


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    manifest=read(run/'reader_counterfactual_manifest.json')
    p=read(run/'reader_causal_protocol_frozen.json')
    from prepare import sha
    if sha(run/'reader_counterfactual_manifest.json')!=p['frozen_manifest_sha256']:
        raise ValueError('Frozen causal inputs changed')
    qid=manifest['qid'];gold=read(NATIVE/'frozen_question_manifest.json')['selected'][3]['answer']
    normalize=runpy.run_path(str(ROOT/'src/hipporag/utils/eval_utils.py'))['normalize_answer']
    old_first={x['input_hash']:x for x in jlines(CLOSURE/'reader_raw_outputs.jsonl') if x['status']=='completed'}
    old_repeats=jlines(CLOSURE/'reader_repeats.jsonl')
    inputs={x['input_hash']:x for x in jlines(CLOSURE/'reader_inputs_frozen.jsonl')}
    baseline=[]
    for label in ('A','B'):
        h=manifest['baseline_cached'][label]['input_hash']
        existing=[old_first[h]]+[x for x in old_repeats if x['input_hash']==h]
        if len(existing)!=5:raise ValueError('Historical A/B five outputs changed')
        for i,x in enumerate(existing):
            if sha_bytes(x['raw_response'].encode())!=manifest['baseline_cached'][label]['response_hashes'][i]:
                raise ValueError('Historical Reader response hash changed')
            baseline.append({'at':x['at'],'status':'completed','condition_id':label+'_cached_native',
              'repeat_ordinal':i+1,'qid':qid,'prompt_hash':h,'ordered_doc_ids':inputs[h]['ordered_passage_ids'],
              'messages':inputs[h]['messages'],'origin':'historical_cache',
              'model_requested':x['model_requested'],'model_actual':x['model_actual'],
              'raw_response':x['raw_response'],'answer':x['answer'],
              'prompt_tokens':x['prompt_tokens'],'completion_tokens':x['completion_tokens']})
    (run/'reader_causal_baselines.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in baseline))
    new=jlines(run/'reader_causal_raw_outputs.jsonl') if (run/'reader_causal_raw_outputs.jsonl').exists() else []
    all_outputs=baseline+new
    scored=[]
    for x in all_outputs:
        a,b=normalize(x['answer']).split(),normalize(gold).split()
        shared=sum((Counter(a)&Counter(b)).values())
        precision=shared/len(a) if a else 0;recall=shared/len(b) if b else 0
        f1=2*precision*recall/(precision+recall) if precision+recall else 0
        em=int(normalize(x['answer'])==normalize(gold))
        scored.append({'condition_id':x['condition_id'],'repeat_ordinal':x['repeat_ordinal'],
          'qid':qid,'prompt_hash':x['prompt_hash'],'answer':x['answer'],'official_em':em,
          'official_f1':f1,'semantic_status':classify(x['answer'],em),
          'model_requested':x['model_requested'],'model_resolved':x['model_actual'],
          'prompt_tokens':x['prompt_tokens'],'completion_tokens':x['completion_tokens'],
          'origin':x.get('origin','new_diagnostic_api'),'evidence_level':'offline_reader_context_diagnostic'
            if x.get('origin')!='historical_cache' else 'cached_native_reader'})
    outcsv(run/'reader_causal_semantic_results.csv',scored,list(scored[0]))
    configs=[{'condition_id':x+'_cached_native','doc_count':5,
              'context_characters':'historical_frozen','modified_position_1based':'',
              'modified_doc_id':'','new_prompt_hash':manifest['baseline_cached'][x]['input_hash']}
             for x in ('A','B')]+manifest['conditions']
    summary=[]
    for c in configs:
        cid=c['condition_id'];xs=[x for x in scored if x['condition_id']==cid]
        cnt=Counter(x['semantic_status'] for x in xs)
        prompt_counts=sorted({int(x['prompt_tokens']) for x in xs})
        versions=sorted({x['model_resolved'] for x in xs})
        summary.append({'condition_id':cid,'prompt_hash':c['new_prompt_hash'],
          'doc_count':c['doc_count'],'context_characters':c['context_characters'],
          'modified_doc_id':c['modified_doc_id'],'modified_position_1based':c['modified_position_1based'],
          'valid_outputs':len(xs),'correct_semantic':cnt['correct_semantic'],
          'explicit_abstention':cnt['explicit_abstention'],
          'unresolved_or_wrong_location':cnt['unresolved_or_wrong_location'],
          'official_em_sum':sum(int(x['official_em']) for x in xs),
          'mean_official_f1':sum(float(x['official_f1']) for x in xs)/len(xs) if xs else '',
          'actual_prompt_token_counts':json.dumps(prompt_counts),
          'resolved_models':json.dumps(versions),
          'complete_five_valid':len(xs)==5,
          'all_raw_outputs_preserved':True})
    outcsv(run/'reader_causal_summary.csv',summary,list(summary[0]))
    write(run/'reader_causal_evaluation.json',{'at':now(),'conditions':len(summary),
        'historical_cached_outputs':len(baseline),'new_valid_outputs':len(new),
        'all_conditions_five_valid':all(x['complete_five_valid'] for x in summary),
        'condition_summary':summary})
    print('CAUSAL_EVAL',[(x['condition_id'][0],x['correct_semantic'],x['explicit_abstention']) for x in summary])

if __name__=='__main__':main()
