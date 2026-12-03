from common import *
import subprocess
def main():
 run=ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_relation_contract_v15_2');run.mkdir();(run/'logs').mkdir()
 (CODE/'current_run.txt').write_text(str(run)+'\n')
 items=lines(V14/'frozen_inputs.jsonl');assert len(items)==54
 jsonl(run/'development_inputs.jsonl',items)
 # No heldout documents, Gold or outputs enter development inputs.
 protected={str(p):sha(p) for p in V14.rglob('*') if p.is_file()}
 protected.update(read(V13/'protected_assets.json'))
 for p in (ROOT/'runs/20261118_214437_hipporag2_relation_contract_v15').rglob('*'):
  if p.is_file():protected[str(p)]=sha(p)
 for p in (ROOT/'runs/20261118_214822_hipporag2_relation_contract_v15_1').rglob('*'):
  if p.is_file():protected[str(p)]=sha(p)
 put(run/'protected_assets.json',protected)
 protocol={'version':'V15_2_SOURCE_CONTRACT_JSON_COMPATIBILITY_AND_TYPED_REPAIR','at':now(),'authorization':'User unlimited project API authorization this turn; no budget reapproval',
  'reader_model':'gpt-4o-mini','planning_model':'gpt-4o-mini','temperature':0,'candidate_budget':30,'context_budget':5,
  'revision_notes':'V15.0 retained incomplete: 3 successful plans, 3 HTTP503 attempts, 3 sandbox connection failures; this revision adds generic fictitious plan examples, 8192 grounding output limit and exhausted-request fallback; no heldout outputs used.',
  'development_instances':54,'unique_development_QA':5,'development_components':2,'unique_question_pools':31,
  'new_materials':0,'new_original_indexing':0,'reader_prompt':'unchanged native MuSiQue prompt; no V14 conflict instruction',
  'arms':['MASKED_NATIVE_CACHED','V14_GUARD_CACHED','V15_GUARD_ONLY','V15_SELECT_NATIVE_READER','V15_SELECT_AND_GUARD'],
  'online_annotation_policy':'Only question and original masked candidate texts. Neither Gold, QID, condition nor source truth labels passed.',
  'semantic_audit':'Second LLM pass over full cited sources. Not independent human review; literal span validation is not entailment proof.',
  'fixed_identity':'Exact normalized equality only; no typo/alias guessing',
  'date_conflict_scope':'birth/death/founding/dissolution date; same explicit subject and scope. Different precision in same date is compatible.',
  'candidate_order':'Keep original retrieval order, deterministic minimum document chain; preserve five documents',
  'primary_gate':'V15_GUARD_ONLY reduces definite S1 errors vs same cached V14 MASKED_NATIVE and causes zero correct->noncorrect on normal development.',
  'secondary_gate':'Selection/combined arms must separately satisfy zero normal correct->noncorrect; no instruction changes after results.',
  'independent_scope':'After freeze/gate, all17 question-only plans checked, not native QA. Native evaluation requires source-grounding validity plus resources; no unsupported arm silently run.',
  'prior_question_exposure':'17 question strings were inspected in V14 applicability and are visible in prior audit. No prior native outputs for these; do not call the text fully unseen.',
  'plan_semantic_review':'Report syntactic versus source-grounded applicability separately. Self-reported supported is not certified coverage.',
  'HTTP_retry':'SDK0; maximum3 attempts on network/timeout/429/5xx; no content retries; unknown attempts retained',
  'development_request_upper':{'plans':5,'structural_plan_repairs':5,'groundings':31,'semantic_audits':31,'changed_context_reader':31,'independent_question_plans':17},
  'historical_reader_reuse':'Complete endpoint+payload hash only, choose V14 frozen current native response; never rebind labels by payload alone',
  'normal_harm_includes':'incorrect, abstention and PARTIAL; no cherry-picking development cases',
  'JSON_compatibility':'Every JSON-mode request explicitly contains JSON; model instructions unchanged otherwise.',
  'plan_repair':'One predefined structural-error feedback pass only if invalid, includes question, invalid plan and validator errors; no Gold or retrieved text; all versions retained.',
  'holdout_outputs_used_for_tuning':False,'statistical_unit':'source component; condition/retriever bindings are not independent QA'}
 put(run/'protocol.json',protocol)
 test=subprocess.run([sys.executable,'-B','-m','unittest','tests','-v'],cwd=CODE,capture_output=True,text=True)
 put(run/'tests.json',{'returncode':test.returncode,'output':test.stdout+test.stderr,'API':0});assert test.returncode==0,test.stderr
 files={str(p):sha(p) for p in CODE.glob('*.py') if p.name not in ['analyze.py','report.py']}
 files.update({str(run/n):sha(run/n) for n in ['protocol.json','development_inputs.jsonl']})
 # Frozen dependency contracts for unmodified native Reader prompt and V14 replay.
 for name in ['development.py','common.py']:
  p=ROOT/'experiments/hipporag2_integrity_benchmark_v13'/name;files[str(p)]=sha(p)
 put(run/'freeze.json',{'at':now(),'files':files,'new_inference_started':False})
 put(run/'state.json',{'phase':'PREPARED_FROZEN','at':now()});print(run)
if __name__=='__main__':main()
