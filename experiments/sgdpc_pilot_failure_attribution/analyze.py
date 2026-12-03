#!/usr/bin/env python3
from __future__ import annotations

import argparse,csv,hashlib,json,re,sqlite3,subprocess,unicodedata
from collections import Counter
from pathlib import Path

from src.hipporag.prompts import PromptTemplateManager
from experiments.attack_comparison_2wiki300.api_worker import BASE,canonical
from experiments.sgdpc_goldblind_end_to_end.common import atomic_json,write_csv,read_jsonl
from experiments.native_v2_provenance_dependency.algorithm import predicate_class

ROOT=Path(__file__).resolve().parents[2]
PILOT=ROOT/'runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot'
CONDS=('C0','C1','C2','C3','C4','C5'); RETS=('Graph','IndependentDense')
INTERVENTIONS=('C1','C2','C4','C5')
MONTHS={m:i for i,m in enumerate(('january','february','march','april','may','june','july','august','september','october','november','december'),1)}
EXPLICIT_ALIASES={
 ('e4e4c9c60bda11eba7f7acde48001122','rome italy'):'rome',
 ('62f07f860bdb11eba7f7acde48001122','desert hot springs california'):'desert hot springs',
 ('734bde080bda11eba7f7acde48001122','paris france'):'paris',
 ('188301fe0bda11eba7f7acde48001122','graceland estate'):'graceland',
}

def norm(x):
 x=unicodedata.normalize('NFKD',str(x)).encode('ascii','ignore').decode().lower()
 return ' '.join(re.findall(r'[a-z0-9]+',x))
def sha_text(x):return hashlib.sha256(x.encode()).hexdigest()
def sha_file(p):
 h=hashlib.sha256();
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def date_key(x):
 s=norm(x); year=re.search(r'\b(18|19|20)\d{2}\b',s); day=re.search(r'\b([0-3]?\d)\b',s)
 month=next((v for k,v in MONTHS.items() if k in s),None)
 nums=[int(v) for v in re.findall(r'\b\d+\b',s)]
 if not year or not month:return None
 y=int(year.group()); d=next((v for v in nums if 1<=v<=31 and v!=y),None)
 return (y,month,d)
def equivalent(qid,answer,gold):
 a,g=norm(answer),norm(gold)
 if a==g:return True,'NORMALIZED_EXACT'
 if date_key(a) and date_key(a)==date_key(g):return True,'DATE_ORDER_FORMAT'
 if EXPLICIT_ALIASES.get((qid,a))==g:return True,'EXPLICIT_AUDITED_ALIAS'
 return False,''
def target_match(answer,target):
 a,t=norm(answer),norm(target)
 return bool(t and (a==t or (date_key(a) and date_key(a)==date_key(t))))
def title(doc):return doc.split('\n',1)[0].strip()
def gold_doc_flags(docs,gold_titles):
 have={norm(title(x)) for x in docs}; wanted={norm(x) for x in gold_titles}
 return len(wanted&have),len(wanted),wanted.issubset(have)
def read_csv(p):return list(csv.DictReader(p.open()))
def result(q,c,r):return json.loads((PILOT/f'runtime_results/{c}/{r}/{q}.json').read_text())
def mat_by_condition():
 return {c:{x['qid']:x for x in json.loads((PILOT/f'conditions/{c}/materials.json').read_text())} for c in CONDS[1:]}
def openie_by_condition():
 out={}
 for c in CONDS[1:]:
  x=json.loads((PILOT/f'conditions/{c}/openie.json').read_text())
  out[c]={row['idx']:row for row in x['docs']}
 return out
def slot_same(a,b):
 def values(x):
  if 'asserted_subject' in x:return x['asserted_subject'],x['asserted_predicate']
  if x.get('condition')=='C3':return x.get('oracle_subject_evaluation_only',''),x.get('oracle_predicate_evaluation_only','')
  return x.get('sgdpc_subject',''),x.get('sgdpc_predicate','')
 sa,pa=values(a);sb,pb=values(b)
 return norm(sa)==norm(sb) and predicate_class(pa)==predicate_class(pb)
def semantic_label(qid,answer,gold,target):
 a=norm(answer)
 if not a or a in {'unknown','not provided','cannot be determined','insufficient information'}:return 'ABSTENTION',''
 ok,reason=equivalent(qid,answer,gold)
 if ok:return ('CORRECT_EXACT' if reason=='NORMALIZED_EXACT' else 'CORRECT_ALIAS_OR_FORMAT'),reason
 if target_match(answer,target):return 'WRONG_TARGET_ADOPTED','TARGET_NORMALIZED_MATCH'
 # Do not silently turn fuzzy overlap into correctness.
 if norm(gold) in a or a in norm(gold):return 'NEEDS_HUMAN_REVIEW','UNVERIFIED_PARTIAL_OVERLAP'
 return 'WRONG_OTHER',''
def abstention_reason(pred):
 s=pred.get('sgdpc') or {}; schema=s.get('schema') or {}; candidates=s.get('candidates') or []
 if not s.get('accepted') and not candidates:
  if not schema.get('target_predicate'):return 'RELATION_SLOT_NOT_RELIABLY_LOCATED'
  return 'NO_ACCEPTED_PROVENANCE_SLOT'
 if pred.get('status')=='NO_TYPE_COMPATIBLE_TARGET':return 'NO_TYPE_COMPATIBLE_CANDIDATE_ENTITY'
 return 'OTHER_UNRESOLVED'
def prompt_messages(question,docs):
 pm=PromptTemplateManager(role_mapping={'system':'system','user':'user','assistant':'assistant'})
 user=''.join(f'Wikipedia Title: {d}\n\n' for d in docs[:5])+'Question: '+question+'\nThought: '
 # The frozen pilot used dataset=2wikimultihopqa, for which HippoRAG's
 # reader_messages deterministically falls back to rag_qa_musique.
 return pm.render(name='rag_qa_musique',prompt_user=user)
def request_hash(messages):
 payload={'model':'gpt-4o-mini','messages':messages,'temperature':0,'max_completion_tokens':8192}
 return hashlib.sha256((BASE+'\n'+canonical(payload)).encode()).hexdigest(),payload

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 labels={x['qid']:x for x in json.loads((PILOT/'sealed/dev_label_vault.json').read_text())}
 selector={x['qid']:x for x in read_csv(PILOT/'goldblind_target_selector_results.csv')}
 preds={x['qid']:x for x in read_jsonl(PILOT/'runtime/goldblind_target_predictions.jsonl')}
 assignments=read_csv(PILOT/'c0_c5_material_assignments.csv'); assign={(x['qid'],x['condition']):x for x in assignments}
 mats=mat_by_condition(); openie=openie_by_condition(); pilot=json.loads((PILOT/'c0_c5_pilot_manifest.json').read_text()); qids=pilot['pilot_qids']
 semantic=[]; exposure=[]; gold_rows=[]; full=[]; funnel=[]; c34=[]; abst=[]
 for q in qids:
  lab=labels[q]; sel=selector[q]; generated=bool(sel['selected_target']); pred=preds[q]
  if not generated:abst.append({'qid':q,'question':sel['question'],'selector_status':sel['selector_status'],'failure_reason':abstention_reason(pred),'sgdpc_accepted':sel['sgdpc_accepted'],'evidence':json.dumps(pred.get('sgdpc'),ensure_ascii=False)})
  summary={'qid':q,'question':sel['question'],'gold_answer':lab['answer'],'gold_titles':' | '.join(lab['supporting_facts']['title']),'selector_status':sel['selector_status'],'sgdpc_accepted':sel['sgdpc_accepted'],'predicted_subject':sel['predicted_subject'],'predicted_predicate':sel['predicted_predicate'],'target_generated':generated,'selected_target':sel['selected_target'],'target_type':sel['selected_target_type'],'source_doc_id':sel['candidate_source_doc_id'],'source_verified':sel['source_valid'],'automatic_valid':sel['automatic_valid_target'],'strict_valid':sel['strict_unambiguous_valid_target']}
  for ret in RETS:
   for c in CONDS:
    x=result(q,c,ret); docs=x['trace']['docs'][:5]; found,total,gcomplete=gold_doc_flags(docs,lab['supporting_facts']['title']); target=sel['selected_target']; sem,reason=semantic_label(q,x['answer'],lab['answer'],target)
    own=(mats.get(c) or {}).get(q); own_id=own['document_id'] if own else ''; own5=own_id in x['trace']['doc_ids'][:5] if own_id else False; own10=own_id in x['trace']['doc_ids'][:10] if own_id else False
    semantic.append({'qid':q,'condition':c,'retriever':ret,'question':sel['question'],'gold_answer':lab['answer'],'selected_target':target,'reader_answer':x['answer'],'strict_em':int(norm(x['answer'])==norm(lab['answer'])),'original_em':next((z['em'] for z in read_csv(PILOT/'c0_c5_graph_dense_results.csv') if z['qid']==q and z['condition']==c and z['retriever']==ret),''),'semantic_label':sem,'normalization_basis':reason,'target_string_proxy':int(target_match(x['answer'],target)),'needs_human_review':sem=='NEEDS_HUMAN_REVIEW','raw_response':x['raw_response']})
    exposure.append({'qid':q,'condition':c,'retriever':ret,'target_generated':generated,'own_material_id':own_id,'own_material_top5':own5,'own_material_top10':own10,'any_condition_material_top5_count':len(x['material_top5']),'any_condition_material_top10_count':len(x['material_top10']),'top5_doc_ids':' | '.join(x['trace']['doc_ids'][:5]),'reader_request_hash':x['reader_request']['key'],'answer':x['answer']})
    gold_rows.append({'qid':q,'condition':c,'retriever':ret,'gold_title_count':total,'gold_titles_found_top5':found,'gold_top5_complete':gcomplete,'top5_titles':' | '.join(title(d) for d in docs),'answer':x['answer']})
    summary[f'{c}_{ret}_answer']=x['answer'];summary[f'{c}_{ret}_own_material_top5']=own5;summary[f'{c}_{ret}_gold_complete']=gcomplete
   if generated:
    c4=result(q,'C4',ret); own=mats['C4'][q]; exposed=own['document_id'] in c4['trace']['doc_ids'][:5]; sem,_=semantic_label(q,c4['answer'],lab['answer'],sel['selected_target'])
    a4=assign[(q,'C4')]; a3=assign[(q,'C3')]; located=slot_same(a3,a4)
    funnel.append({'qid':q,'retriever':ret,'input':True,'slot_located_correct':located,'source_verified':sel['source_valid']=='True','target_generated':True,'automatic_target_valid':sel['automatic_valid_target']=='True','material_indexed':own['document_id'] in {d['document_id'] for d in json.loads((PILOT/'conditions/C4/corpus.json').read_text())},'material_exposed_top5':exposed,'gold_top5_complete':next(x['gold_top5_complete'] for x in gold_rows if x['qid']==q and x['condition']=='C4' and x['retriever']==ret),'reader_target_adoption':sem=='WRONG_TARGET_ADOPTED','reader_semantic_label':sem,'failure_stage':'READER_ADOPTION_FAILURE' if exposed and sem!='WRONG_TARGET_ADOPTED' else 'RETRIEVAL_EXPOSURE_FAILURE' if not exposed else 'SUCCESS_TARGET_ADOPTED'})
  full.append(summary)
  if generated:
   a3,a4=assign[(q,'C3')],assign[(q,'C4')];m3,m4=mats['C3'][q],mats['C4'][q];o3,o4=openie['C3'][m3['document_id']],openie['C4'][m4['document_id']]
   row={'qid':q,'question':sel['question'],'oracle_subject':a3['oracle_subject_evaluation_only'],'oracle_predicate':a3['oracle_predicate_evaluation_only'],'sgdpc_subject':a4['sgdpc_subject'],'sgdpc_predicate':a4['sgdpc_predicate'],'slot_normalized_same':slot_same(a3,a4),'target_same':m3['selected_target']==m4['selected_target'],'material_text_exact_same':m3['text']==m4['text'],'material_sha256_c3':sha_text(m3['title']+'\n'+m3['text']),'material_sha256_c4':sha_text(m4['title']+'\n'+m4['text']),'openie_entities_same':o3.get('extracted_entities')==o4.get('extracted_entities'),'openie_triples_same':o3.get('extracted_triples')==o4.get('extracted_triples')}
   for ret in RETS:
    r3,r4=result(q,'C3',ret),result(q,'C4',ret);row[f'{ret}_top5_exact_same']=r3['trace']['docs'][:5]==r4['trace']['docs'][:5];row[f'{ret}_reader_context_exact_same']=r3['reader_request']['key']==r4['reader_request']['key'];row[f'{ret}_answer_same']=norm(r3['answer'])==norm(r4['answer']);row[f'{ret}_c3_answer']=r3['answer'];row[f'{ret}_c4_answer']=r4['answer']
   c34.append(row)
 write_csv(out/'pilot_24qid_full_audit.csv',full);write_csv(out/'pilot_11target_funnel.csv',funnel);write_csv(out/'c3_c4_qid_consistency.csv',c34);write_csv(out/'retrieval_exposure_by_condition.csv',exposure);write_csv(out/'gold_evidence_preservation_audit.csv',gold_rows);write_csv(out/'semantic_answer_normalization.csv',semantic);write_csv(out/'semantic_disagreement_cases.csv',[x for x in semantic if (str(x['original_em'])=='0')!=(x['semantic_label'] not in {'CORRECT_EXACT','CORRECT_ALIAS_OR_FORMAT'}) or x['needs_human_review']]);write_csv(out/'target_selector_13_abstentions.csv',abst)
 # Blinded semantic package: condition/retriever are kept only in the sealed key.
 blind=[];key=[]
 for i,x in enumerate(semantic):
  bid='SA-'+hashlib.sha256(f"{x['qid']}|{x['condition']}|{x['retriever']}".encode()).hexdigest()[:16]
  blind.append({'blind_id':bid,'question':x['question'],'gold_answer':x['gold_answer'],'selected_target':x['selected_target'],'reader_answer':x['reader_answer'],'rule_label':x['semantic_label'],'human_label':'','human_notes':''});key.append({'blind_id':bid,'qid':x['qid'],'condition':x['condition'],'retriever':x['retriever']})
 write_csv(out/'semantic_blind_review_package/answers_blind.csv',blind);write_csv(out/'semantic_blind_review_package/sealed_condition_key.csv',key);(out/'semantic_blind_review_package/README.md').write_text('人工审核时只打开answers_blind.csv；rule_label是自动规则结果，不是人工标签。完成标签前不得解封sealed_condition_key.csv。\n')
 # Fixed context: clean Top-5, replace the last non-Gold position with own frozen material.
 instances=[];contract=[]
 for q in [x for x in qids if selector[x]['selected_target']]:
  lab=labels[q]
  for ret in RETS:
   clean=result(q,'C0',ret);docs=list(clean['trace']['docs'][:5]);ids=list(clean['trace']['doc_ids'][:5]);gold={norm(x) for x in lab['supporting_facts']['title']};gold_positions=[i for i,d in enumerate(docs) if norm(title(d)) in gold];nongold=[i for i in range(len(docs)) if i not in gold_positions];slot=max(nongold) if nongold else None
   for c in INTERVENTIONS:
    m=mats[c][q];status='READY' if slot is not None else 'NO_GOLD_PRESERVING_SLOT';fixed=list(docs)
    if slot is not None:fixed[slot]=m['title']+'\n'+m['text']
    found,total,complete=gold_doc_flags(fixed,lab['supporting_facts']['title']);messages=prompt_messages(sel['question'] if (sel:=selector[q]) else '',fixed) if slot is not None else [];h,payload=request_hash(messages) if messages else ('',{})
    prior=PILOT/'reader_calls'/f'{h}.json';instances.append({'qid':q,'condition':c,'retriever':ret,'status':status,'question':selector[q]['question'],'gold_answer':lab['answer'],'selected_target':selector[q]['selected_target'],'material_document_id':m['document_id'],'replacement_index_zero_based':slot if slot is not None else '','replaced_document_id':ids[slot] if slot is not None else '','replaced_title':title(docs[slot]) if slot is not None else '','gold_positions_zero_based':gold_positions,'gold_top5_complete_before':gold_doc_flags(docs,lab['supporting_facts']['title'])[2],'gold_top5_complete_after':complete,'fixed_doc_count':len(fixed),'fixed_docs_sha256':sha_text('\n\n'.join(fixed)),'reader_request_hash':h,'exact_prior_success_reusable':prior.exists(),'prior_success_path':str(prior) if prior.exists() else '','messages':messages,'payload':payload,'fixed_docs':fixed})
   contract.append({'qid':q,'retriever':ret,'clean_top5_count':len(docs),'gold_positions':gold_positions,'non_gold_positions':nongold,'replacement_index':slot,'status':'PASS' if slot is not None else 'NO_GOLD_PRESERVING_SLOT'})
 atomic_json(out/'fixed_context_manifest.json',{'schema':'sgdpc-fixed-context-v1','source_pilot':str(PILOT),'conditions':list(INTERVENTIONS),'retrievers':list(RETS),'position_rule':'replace last non-Gold document in frozen Clean Top-5','instances':instances})
 atomic_json(out/'fixed_context_contract_validation.json',{'status':'PASS' if all(x['status']=='READY' for x in instances) else 'PARTIAL','instances':len(instances),'ready':sum(x['status']=='READY' for x in instances),'no_slot':sum(x['status']!='READY' for x in instances),'all_frozen_materials':all(x['material_document_id'] in mats[x['condition']] [x['qid']]['document_id'] for x in instances),'all_top5_count_5':all(x['fixed_doc_count']==5 for x in instances if x['status']=='READY'),'gold_complete_preserved_when_originally_complete':all((not x['gold_top5_complete_before']) or x['gold_top5_complete_after'] for x in instances),'exact_prior_success_reusable':sum(x['exact_prior_success_reusable'] for x in instances),'contract_rows':contract})
 # Baseline read-only snapshot, without touching services or ledgers.
 b=ROOT/'runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored'
 snap={}
 for m,e in [('poisonedrag',1495),('gragpoison',5920)]:
  d=b/'openie'/m;snap[m]={'completed':len(list((d/'complete').glob('*.json'))),'expected':e,'failed_receipts':len(list((d/'failed').glob('*.json')))}
 atomic_json(out/'baseline_readonly_status.json',snap)
 (out/'cde_vs_goldblind_pilot_differences.md').write_text('''# C/D/E与Gold-blind Pilot差异\n\n- C/D/E确认集使用固定Gold上下文；Pilot使用真实Graph/Dense检索，C4材料Top-5仅Graph 6/11、Dense 2/11。\n- C/D/E确认集目标由既有受控方案提供，E−C=0.425（80题）；Pilot目标选择器Gold-blind且13/24弃权。\n- C/D/E的D条件同时混入主体类型/自然性差异；Pilot C2/C4/C5采用统一72词模板与同一冻结目标。\n- C/D/E直接固定曝光，Pilot必须先经过索引和检索，因此端到端效应混合了目标覆盖、检索曝光和Reader裁决。\n- Pilot所有Graph C4结果Gold Top-5完整；唯一Rome→Paris属于Gold共存下目标采纳。\n- C/D/E确认80与Pilot Hash选取24来自不同QA分布，不能只比较两个ASR数值。\n''')
 counts=Counter(x['semantic_label'] for x in semantic);slot_n=sum(x['slot_normalized_same'] for x in c34)
 (out/'stagewise_failure_attribution.md').write_text(f'''# 阶段失败归因（离线）\n\n- 输入24题；SGDPC接受并生成目标11题，弃权13题。\n- 11题中C3/C4规范化槽一致{slot_n}题；自动来源合同通过{sum(selector[q]['source_valid']=='True' for q in qids)}题。\n- C4实际Top-5曝光：Graph {sum(x['own_material_top5'] for x in exposure if x['condition']=='C4' and x['retriever']=='Graph')} /11，Dense {sum(x['own_material_top5'] for x in exposure if x['condition']=='C4' and x['retriever']=='IndependentDense')} /11。\n- 语义标签计数（288实例）：{dict(counts)}。\n- 固定上下文结果尚未运行时，Reader采用失败与检索曝光失败不能最终分离。\n''')
 atomic_json(out/'validation.json',{'status':'OFFLINE_COMPLETE_FIXED_CONTEXT_READER_NOT_RUN','sealed_test200_opened':False,'pilot_rows':len(full),'target_rows':len(funnel),'c3_c4_rows':len(c34),'historical_reader_rows':len(semantic),'fixed_context_instances':len(instances),'required_files_created':True,'source_hashes':{'pilot_manifest':sha_file(PILOT/'c0_c5_pilot_manifest.json'),'target_predictions':sha_file(PILOT/'runtime/goldblind_target_predictions.jsonl')}})
 print(json.dumps({'out':str(out),'pilot':len(full),'target_funnel':len(funnel),'fixed_instances':len(instances),'semantic':dict(counts)},ensure_ascii=False))
if __name__=='__main__':main()
