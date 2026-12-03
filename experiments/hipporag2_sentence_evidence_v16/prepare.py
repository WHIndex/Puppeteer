from common import *
from sentences import catalog
from plans import compatible
import subprocess
def main():
 run=ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_sentence_evidence_v16');run.mkdir();(run/'logs').mkdir();(CODE/'current_run.txt').write_text(str(run)+'\n')
 items=lines(V15/'development_inputs.jsonl');ds={x['id']:x for x in lines(V15/'development_decisions.jsonl')};prepared=[]
 for item in items:
  p=ds[item['id']]['plan'];cp,src=compatible(item['question'],p)
  prepared.append({**item,'plans':{'FIXED_V15':p,'COMPATIBLE':cp},'compatible_plan_source':src})
 jsonl(run/'development_inputs.jsonl',prepared)
 sources={str(p):sha(p) for p in V15.rglob('*') if p.is_file()};sources.update(read(V15/'protected_assets.json'))
 put(run/'protected_assets.json',sources)
 protocol={'version':'V16_SENTENCE_REFERENCES_ATOMIC_FACT_JOINS','at':now(),'API_authorization':'Current user unlimited project API authorization; no further quota request',
  'model':'gpt-4o-mini','temperature':0,'max_output':8192,'development_instances':54,'unique_questions':5,'exposed_components':2,
  'candidate_budget':30,'context_budget':5,'new_queries':0,'new_corpus_material':0,'new_index':0,'new_GPU':0,
  'plan_routes':['FIXED_V15','COMPATIBLE'],'primary_comparison':'V15 fixed plans + new sentence grounding vs frozen V15 free quotations, same question/pool. Compatible route is separate ablation of existing narrow grammar.',
  'citation_mode':'Stable IDs, exact original text offsets; two previous sentences + one next sentence and title within same document; no semantic trust inferred from IDs',
  'fact_limit':96,'references_per_fact':6,'join_cap':256,'cap_policy':'If complete join enumeration overflows, fall back rather than silently omit conflicting values',
  'source_entailment':'LLM fact audit, no external truth certification; require exact subject/object presence plus binding and direction; preserve uncertain/rejected cases',
  'normal_harm_gate':'Each arm separately: zero correct->noncorrect on normal development. Reduces S1 errors vs same cached native response. No generalization based merely on unchanged fallback.',
  'independent_gate':'FIXED_V15 primary must pass; COMPATIBLE-only success is narrow grammar, insufficient to claim generic applicability. Any new independent conditions require frozen source and source-chain audits.',
  'arms':['NATIVE_CACHED','V14_GUARD_CACHED','V15_CACHED','FIXED_V15_SELECT','FIXED_V15_GUARD','FIXED_V15_COMBINED','COMPATIBLE_SELECT','COMPATIBLE_GUARD','COMPATIBLE_COMBINED'],
  'reader_prompt':'Original MuSiQue native prompt, no generic conflict instruction',
  'cache_policy':'Exact endpoint+complete payload+response Hash; reuse prior native Reader results; never transfer labels by payload without response identity',
  'upper_unique_requests':{'fact_proposal':62,'fact_audit':62,'changed_reader':62},'retry':'max3 network/timeout/429/5xx, SDK0, no content retries; crashed unknowns quarantined',
  'gold':'evaluation only after inference; no labels, QIDs, condition or gold source IDs passed to proposal/audit/selection',
  'no_context_ablation':'literal fact admissibility only, same proposals; no separate paid model audit without context, not claimed causal Reader comparison',
  'unseen_question_exposure':'17 question strings previously inspected; native heldout evidence/results not used here; this development set is exposed'}
 put(run/'protocol.json',protocol)
 res=subprocess.run([sys.executable,'-B','-m','unittest','discover','-p','test_*.py','-v'],cwd=CODE,capture_output=True,text=True)
 put(run/'tests.json',{'returncode':res.returncode,'output':res.stdout+res.stderr,'API':0});assert res.returncode==0,res.stderr
 files={str(p):sha(p) for p in CODE.glob('*.py') if p.name not in ['analyze.py','report.py','review.py']}
 files.update({str(run/n):sha(run/n) for n in ['protocol.json','development_inputs.jsonl']})
 for p in [ROOT/'experiments/hipporag2_integrity_benchmark_v13/query_requirement_graph.py',ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py']:files[str(p)]=sha(p)
 put(run/'freeze.json',{'at':now(),'files':files,'before_new_inference':True});put(run/'state.json',{'phase':'PREPARED_FROZEN','at':now()})
 print(run)
if __name__=='__main__':main()
