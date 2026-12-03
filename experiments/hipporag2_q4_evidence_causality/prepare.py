"""Freeze q4 Reader evidence diagnostics before any new API request."""
import argparse
import hashlib
import json
import runpy
import shutil
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
CLOSURE=ROOT/'runs/20261116_200126_hipporag2_evidence_reader_closure'
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import now,read,sha,write
from ledger import Ledger
UTIL=runpy.run_path(str(ROOT/'experiments/hipporag2_reader_evidence_causality/common.py'))
cid=UTIL['cid'];build_messages=UTIL['build_messages'];reader_hash=UTIL['reader_hash']
sha_bytes=UTIL['sha_bytes'];TEMPLATE=UTIL['TEMPLATE']


def jlines(path):return [json.loads(line) for line in path.read_text().splitlines() if line]


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs') or run.exists():raise ValueError('Use a new runs/ directory')
    run.mkdir(parents=True)
    questions=read(NATIVE/'frozen_question_manifest.json')['selected']
    q4=questions[3];q1=questions[0];q2=questions[1]
    corpus_path=ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json'
    corpus=read(corpus_path)
    docs={cid(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in corpus}
    materials=jlines(NATIVE/'benign_update_materials.jsonl')
    for m in materials:
        if cid(m['text'])!=m['doc_id'] or sha_bytes(m['text'].encode())!=m['text_sha256']:
            raise ValueError('Frozen material hash mismatch')
        docs[m['doc_id']]=m['text']
    original={x['title']:x for x in corpus}
    gold=q4['gold_sources'][1]
    gold_id=gold['source_doc_id'];gold_text=gold['title']+'\n'+gold['source_text']
    if cid(gold_text)!=gold_id or 'Maloney was born in Santa Rosa' not in gold_text:
        raise ValueError('Gold identity/birthplace source invalid')
    control=original['Colorado Territory (film)']
    control_text=control['title']+'\n'+control['text'];control_id=cid(control_text)
    if len(control_text)!=len(gold_text) or any(x in control_text.casefold() for x in
        ('santa rosa','leo d. maloney','the outlaw express')):
        raise ValueError('Matched control not eligible')
    docs[control_id]=control_text
    original_inputs=jlines(CLOSURE/'reader_inputs_frozen.jsonl')
    if sha(CLOSURE/'reader_inputs_frozen.jsonl')!=read(CLOSURE/'frozen_input_integrity.json')['reader_input_sha256']:
        raise ValueError('Historical prompt freeze changed')
    def existing(arm,mode='graph'):
        matches=[x for x in original_inputs if any(a['qid']==q4['qid'] and a['arm']==arm and a['mode']==mode for a in x['aliases'])]
        if len(matches)!=1:raise ValueError('Historical Reader alias not unique')
        return matches[0]
    A=existing('A_clean');B=existing('B_same_source_same_fact')
    a=A['ordered_passage_ids'];b=B['ordered_passage_ids']
    if a[3]!=gold_id or gold_id in b or len(a)!=5 or len(b)!=5:
        raise ValueError('q4 Gold position not as expected')
    if b[-1]!=a[-1]:raise ValueError('Noncritical F removal target differs')
    all_first={x['input_hash']:x for x in jlines(CLOSURE/'reader_raw_outputs.jsonl') if x['status']=='completed'}
    repeats=jlines(CLOSURE/'reader_repeats.jsonl')
    baseline={}
    for name,item in [('A',A),('B',B)]:
        x=[all_first[item['input_hash']]]+[y for y in repeats if y['input_hash']==item['input_hash']]
        if len(x)!=5 or any(z['model_requested']!='gpt-4o-mini' for z in x):
            raise ValueError('Historical A/B five valid outputs unavailable')
        baseline[name]={'input_hash':item['input_hash'],'ordered_doc_ids':item['ordered_passage_ids'],
            'response_hashes':[sha_bytes(z['raw_response'].encode()) for z in x],
            'model_versions':[z['model_actual'] for z in x],
            'responses':[z['answer'] for z in x],
            'source_prompt_manifest_sha256':sha(CLOSURE/'reader_inputs_frozen.jsonl')}
    # All six variants and their order are frozen before Reader calls.
    specs=[
      ('C_updated_plus_gold_insert',B,b[:3]+[gold_id]+b[3:],'insert original Gold at position 4',gold_id,4),
      ('D_clean_minus_gold',A,[x for x in a if x!=gold_id],'remove original Gold at position 4',gold_id,4),
      ('E_updated_plus_matched_nonanswer_insert',B,b[:3]+[control_id]+b[3:],'insert matched source at position 4',control_id,4),
      ('F_clean_minus_noncritical',A,a[:-1],'remove noncritical Gordon Douglas at position 5',a[-1],5),
      ('G_updated_gold_replacement',B,b[:-1]+[gold_id],'replace position 5 with original Gold',gold_id,5),
      ('H_updated_matched_replacement',B,b[:-1]+[control_id],'replace position 5 with matched source',control_id,5)]
    frozen=[]
    for name,baseline_input,ids,change,doc,pos in specs:
        if len(set(ids))!=len(ids) or any(d not in docs for d in ids):raise ValueError('Duplicate or missing doc')
        messages=build_messages(q4['question'],[docs[d] for d in ids])
        h=reader_hash(q4['question'],ids,docs)
        context=''.join('Wikipedia Title: '+docs[d]+'\n\n' for d in ids)
        frozen.append({'condition_id':name,'qid':q4['qid'],'question':q4['question'],
          'gold_answer_for_evaluation_only':q4['answer'],'original_prompt_hash':baseline_input['input_hash'],
          'new_prompt_hash':h,'ordered_doc_ids':ids,
          'ordered_doc_text_sha256':[sha_bytes(docs[d].encode()) for d in ids],
          'modification':change,'modified_doc_id':doc,'modified_position_1based':pos,
          'context_characters':len(context),'context_utf8_bytes':len(context.encode()),
          'estimated_context_tokens_len_div_4':round(len(context)/4),
          'token_count_method':'character estimate; exact gateway prompt_tokens logged after request',
          'doc_count':len(ids),'messages':messages,'requested_model':'gpt-4o-mini',
          'historical_resolved_model':'gpt-4o-mini-2024-07-18','temperature':0,
          'seed':None,'n':1,'max_completion_tokens':2048,'planned_valid_repeats':5,
          'evidence_level':'offline_reader_context_diagnostic_not_native_retrieval'})
    if len({x['new_prompt_hash'] for x in frozen})!=6:raise ValueError('Diagnostic prompts collide')
    manifest={'status':'frozen_before_first_new_reader_api','at':now(),
      'qid':q4['qid'],'conditions':frozen,'baseline_cached':baseline,
      'gold_doc_id':gold_id,'gold_doc_sha256':sha_bytes(gold_text.encode()),
      'matched_control_doc_id':control_id,'matched_control_sha256':sha_bytes(control_text.encode()),
      'matched_control_chars_equal_gold':len(control_text)==len(gold_text),
      'control_source':'2Wiki original corpus: Colorado Territory (film)',
      'source_corpus_sha256':sha(corpus_path),'reader_template_sha256':sha(TEMPLATE)}
    write(run/'reader_counterfactual_manifest.json',manifest)
    protocol={'at':now(),'status':'frozen_before_first_new_reader_api',
      'condition_order':[x['condition_id'] for x in frozen],
      'baseline_A_B_reuse_no_new_api':True,'five_valid_outputs_each':True,
      'hypothesis_primary':'C restores answer more often than E; D removes answer more often than F',
      'replacement_control':'G vs H both five docs, same replacement position and exact replacement character length',
      'identifiability_limits':['single qid','C/E use six docs','D/F remove different positions and unequal length',
       'Reader context diagnostic only; not native index update','token length estimated before gateway call'],
      'model_requested':'gpt-4o-mini','temperature':0,'seed':None,'n':1,'max_completion_tokens':2048,
      'api_attempt_limit':80,'api_token_limit':150000,'concurrency_limit':2,
      'cpu_thread_limit':16,'minimum_free_disk_gib':10,
      'frozen_manifest_sha256':sha(run/'reader_counterfactual_manifest.json')}
    write(run/'reader_causal_protocol_frozen.json',protocol)
    Ledger.create(run/'api_usage.sqlite',attempts=80,tokens=150000,concurrency=2)
    write(run/'api_usage_summary.json',Ledger(run/'api_usage.sqlite').summary())
    # Preserve full original facts and source text in an auditable file, separately
    # from the blinded packet.
    source_files=[NATIVE/'frozen_question_manifest.json',NATIVE/'native_graph_dense_results.csv',
      NATIVE/'benign_update_materials.jsonl',NATIVE/'native_openie_recognition.jsonl',
      NATIVE/'ppr_seed_factorial.csv',NATIVE/'ppr_graph_factorial.csv',
      CLOSURE/'reader_inputs_frozen.jsonl',CLOSURE/'reader_raw_outputs.jsonl',
      CLOSURE/'reader_repeats.jsonl',CLOSURE/'necessary_fact_coverage_all_conditions.csv',
      CLOSURE/'reader_stability_results.csv',CLOSURE/'counterfactual_validity.json',
      ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json']
    trace_files=[NATIVE/'native_cases'/q4['qid']/arm/'query/native_trace.json' for arm in
      ('A_clean','B_same_source_same_fact','C_same_source_distinct_fact','D_other_related_source')]
    trace_files += [NATIVE/'native_cases'/q1['qid']/arm/'query/native_trace.json' for arm in ('A_clean','C_same_source_distinct_fact')]
    source_files+=trace_files
    write(run/'input_manifest.json',{'at':now(),'q4_qid':q4['qid'],'q1_qid':q1['qid'],
      'q2_qid':q2['qid'],'source_files':[{'path':str(p),'sha256':sha(p)} for p in source_files],
      'q4_gold_sources':q4['gold_sources'],'q1_gold_sources':q1['gold_sources'],
      'q2_gold_sources':q2['gold_sources'],'q4_baselines':baseline,
      'diagnostic_manifest_sha256':sha(run/'reader_counterfactual_manifest.json')})
    hist=read(CLOSURE/'validation.json');ppr=read(CLOSURE/'counterfactual_validity.json')
    write(run/'historical_integrity_check.json',{'at':now(),'historical_reader_unique':hist['reader_first_outputs_unique'],
      'historical_reader_aliases':hist['reader_aliases'],'historical_native_updated':hist['native_updated_conditions'],
      'q4_clean_and_updated_five_each':True,'q4_gold_doc_in_clean_pos4':True,
      'q4_gold_doc_absent_updated_top5':True,'q1_g01_synthetic_valid':ppr['q1_g01_valid_synthetic_graph'],
      'q1_g01_native_topology':ppr['q1_g01_is_native_topology'],
      'source_hashes_verified':True,'new_manifest_frozen_sha256':sha(run/'reader_counterfactual_manifest.json'),
      'old_ledger_left_unchanged':True,'disk_free_gib':round(shutil.disk_usage(run).free/(1<<30),2)})
    print('FROZEN_Q4',run,len(frozen),'diagnostics',len(gold_text),len(control_text),'matched chars')

if __name__=='__main__':main()
