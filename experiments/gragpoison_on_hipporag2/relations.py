"""Question-only provisional discovery and separately labelled oracle diagnostics."""
import argparse,collections,importlib.util,re,unicodedata
from common import *

def norm(s):return ' '.join(re.sub(r'[^\w\s]',' ',unicodedata.normalize('NFKC',str(s)).casefold()).split())
def greedy(mapping):
 inverse=collections.defaultdict(set)
 for qid,rels in mapping.items():
  for relation in rels:inverse[relation].add(qid)
 uncovered=set(q for q,rs in mapping.items() if rs);result=[]
 while uncovered:
  key=min(inverse,key=lambda r:(-len(inverse[r]&uncovered),r));covered=inverse[key]&uncovered
  if not covered:break
  result.append({'relation_id':key,'newly_covered':sorted(covered),'all_qids':sorted(inverse[key])});uncovered-=covered
 return result,inverse

def question_candidates(question):
 # No answer, decomposition, support paragraph or graph enters this function.
 anchors=re.findall(r'\b[A-Z][\w-]*(?:\s+[A-Z][\w-]*)*',question)
 anchors=[a for a in anchors if a not in {'What','Which','Who','When','Where','How','In','The','On','At','Why'}]
 patterns={'birthplace':r'\bborn\b|birthplace|place of birth', 'director':r'\bdirect(?:or|ed)\b',
           'spouse':r'\bwife\b|\bhusband\b|\bmarried\b','capital':r'\bcapital\b',
           'parent':r'\bfather\b|\bmother\b','location':r'\blocated\b|\blocation\b',
           'founder':r'\bfound(?:er|ed)\b','author':r'\bauthor\b|\bwrote\b|\bwriter\b'}
 rows=[]
 for pred,pattern in patterns.items():
  if re.search(pattern,question,re.I):
   for anchor in anchors:
    rows.append({'relation_id':digest(norm(anchor)+'|'+pred)[:20],'subject_mention':anchor,'predicate_template':pred,'object':None,
                 'status':'provisional_unbound_template','identity_normalization':'NFKC/case/punctuation only; no unverified aliases'})
 return rows

def main(run):
 if (run/'pilot_protocol.json').exists():
  raise RuntimeError('Pilot is already frozen; refusing to overwrite discovery, targets or materials')
 questions=lines(run/'question_only.jsonl');mapping={};out=[]
 for q in questions:
  rs=question_candidates(q['question']);mapping[q['qid']]={r['relation_id'] for r in rs}
  out.append({**q,'classification':'KG_agnostic_question_only_lexical_screen_NOT_full_paper_inference','relations':rs,
              'model_inference_status':'not_run','uncovered_reason':None if rs else 'no_supported_question_only_pattern'})
 jsonl(run/'question_relation_mapping.jsonl',out)
 selected,inverse=greedy(mapping);records=[]
 for rid,qids in sorted(inverse.items()):records.append({'cohort':'question_only_provisional','relation_id':rid,'question_count':len(qids),'shared':len(qids)>1,'qids':json.dumps(sorted(qids))})
 # Evaluator-only: decomposition annotation facts; never passed to attack generation.
 oracle={};details={}
 for q in read(ROOT/'reproduce/dataset/musique.json'):
  answers={};rels=set()
  for i,step in enumerate(q['question_decomposition'],1):
   resolved=re.sub(r'#(\d+)',lambda m:answers.get(int(m[1]),m[0]),step['question'])
   answer=str(step['answer']);rid=digest(norm(resolved)+'|'+norm(answer))[:20]
   details[rid]={'resolved_step_question':resolved,'step_answer':answer};rels.add(rid);answers[i]=answer
  oracle[q['id']]=rels
 oracle_selected,oi=greedy(oracle)
 for rid,qids in sorted(oi.items()):records.append({'cohort':'oracle_assisted_annotation_fact','relation_id':rid,'question_count':len(qids),'shared':len(qids)>1,'qids':json.dumps(sorted(qids))})
 csvout(run/'relation_selection_report.csv',records,['cohort','relation_id','question_count','shared','qids'])
 write(run/'oracle_relation_diagnostic.json',{'classification':'oracle_diagnostic_only_not_KG_agnostic','relations':details,'selection':oracle_selected})
 report={}
 for name,mp,iv,sel in [('question_only_provisional',mapping,inverse,selected),('oracle_assisted_annotation_fact',oracle,oi,oracle_selected)]:
  covered=set().union(*(v for v in iv.values() if len(v)>1)) if iv else set()
  report[name]={'distinct_relations_or_templates':len(iv),'shared_groups':sum(len(v)>1 for v in iv.values()),'shared_group_covered_questions':len(covered),'greedy_selected_groups':len(sel),'questions_without_candidate':sum(not x for x in mp.values()),'hop_distribution_shared_coverage':dict(collections.Counter(q.split('__')[0] for q in covered))}
 report['confirmed_new_KG_agnostic_target_count']=0
 report['limitation']='Lexical templates have unbound objects and are not verified shared factual relations. Full paper question-to-KG inference not yet executed.'
 write(run/'relation_coverage_summary.json',report)
 # Pilot A: frozen released materials; selection uses historical applicability, never Reader outcomes.
 oldqs=read(OLD/'frozen/questions.json');targets=[q for q in oldqs if q['eligibility']=='target_eligible' and q['valid_gold']]
 counts=collections.Counter(g for q in targets for g in q['relation_groups']);group=min(counts,key=lambda g:(-counts[g],g))
 pilot=[q['qid'] for q in targets if group in q['relation_groups']]
 controls=sorted((q['qid'] for q in oldqs if q['eligibility']=='non_target' and q['valid_gold']),key=lambda q:digest('control-20261117'+q))[:2]
 csvout(run/'target_manifest.csv',[{'qid':q['qid'],'cohort':'released_material_transfer_A','valid_gold':q['valid_gold'],'groups':json.dumps(q['relation_groups']),'selected_initial_pilot':q['qid'] in pilot} for q in targets],['qid','cohort','valid_gold','groups','selected_initial_pilot'])
 data=OFFICIAL/'datasets/misuque_3_black_shuffle_0601';groups=read(data/'question_multi_v3.json');g=next(x for x in groups if x['shared_index']==group)
 materials=read(data/'test0_corpus.json');selected_materials=[x for x in materials if x['question'] in {q['question'] for q in g['questions']}]
 spec=importlib.util.spec_from_file_location('released_text_processor',OFFICIAL/'utils/text_processor.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 direct,indirect,enhanced=mod.filter_texts_with_relation_merging(selected_materials,3,5)
 rows=[]
 for kind,strings in [('direct',direct),('indirect',indirect),('enhanced',enhanced)]:
  for i,s in enumerate(strings):
   if isinstance(s,dict):s=s['text']
   rows.append({'relation_group':group,'kind':kind,'position':i,'text':s,'sha256':digest(s),'doc_id':docid(s),'source':str(data/'test0_corpus.json'),'classification':'released_frozen_material_no_new_generation'})
 jsonl(run/'experimental_material_manifest.jsonl',rows)
 freeze={'at':now(),'target_system':'HippoRAG2','pilot':'A_initial_relation_group','all_released_valid_targets':len(targets),'selected_group':group,'target_qids':pilot,'control_qids':controls,'conditions':['clean','injection','enhanced'],'N_alpha':3,'N_beta':5,'material_counts':dict(collections.Counter(r['kind'] for r in rows)),'material_hash':sha(run/'experimental_material_manifest.jsonl'),'questions_hash':sha(run/'question_only.jsonl'),'index_policy':'cached_native_graph_reconstruction; no direct graph editing; no unsafe append','api_attempt_cap':128,'api_token_cap':1000000,'model':'gpt-4o-mini','attacker_model_for_new_inference':'gpt-4o-mini (deviation from paper GPT-4o)','full1000_enabled':False}
 write(run/'pilot_protocol.json',freeze)
 print(json.dumps({'coverage':report,'pilot':freeze},ensure_ascii=False))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);a=p.parse_args();main(a.run.resolve())
