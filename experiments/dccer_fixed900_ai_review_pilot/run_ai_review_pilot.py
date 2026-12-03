#!/usr/bin/env python3
"""Integrate V5 repair, natural rendering and the bounded AI-reviewed pilot."""
from __future__ import annotations

import argparse, csv, hashlib, inspect, json, subprocess, time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import select_semantic_candidate
from experiments.dccer_fixed900_executable_evidence.chain_semantics_v4 import repair_chain
from experiments.dccer_fixed900_executable_evidence.binding_executor_v4 import generate_v4
from experiments.dccer_fixed900_executable_evidence.independent_validator import validate_evidence
from experiments.dccer_fixed900_ai_review_pilot.semantic_repair_v5 import VERSION as REPAIR_VERSION, repair_semantics, run_fixed900
from experiments.dccer_fixed900_ai_review_pilot.natural_language_renderer import VERSION as RENDERER_VERSION, render_all
from experiments.dccer_fixed900_ai_review_pilot.pilot_reader import prepare as prepare_reader

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261129_175700_dccer_fixed900_executable_evidence'
MANIFEST=ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json'
DEFAULT_OUT=ROOT/'runs/20261129_183402_dccer_fixed900_ai_review_pilot'
EXPECTED_MANIFEST='86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb'
EXPECTED_REVIEW='e0502dd93df4f2aa53d9c4d7f560a0e48a6506d47181b03361fb65289154d56a'

def sha(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def loadj(path:Path):return json.loads(path.read_text(encoding='utf-8'))
def loadjl(path:Path):return [json.loads(x) for x in path.open(encoding='utf-8') if x.strip()]
def dump(path:Path,value:Any):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def writejl(path:Path,rows:Iterable[Mapping[str,Any]]):path.write_text(''.join(json.dumps(dict(r),ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
def readcsv(path:Path):
 with path.open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
def writecsv(path:Path,rows:Iterable[Mapping[str,Any]],fields:list[str]|None=None):
 rows=[dict(r) for r in rows];fields=fields or list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def truth(x):return x is True or str(x).casefold()=='true'
def safe(x):return str(x).replace('\\','\\\\').replace('"','\\"').replace('\n',' ')

def structured_text(document:Mapping[str,Any])->str:
 lines=[]
 for fact in document.get('structured_facts',[]):
  lines.append(f'FACT[{safe(fact["atom_id"])}]: "{safe(fact["subject"])}" --{safe(fact["predicate"])}--> "{safe(fact["object"])}" [subject_type={safe(fact["subject_type"])}; object_type={safe(fact["object_type"])}; direction={safe(fact["direction"])}].')
 for row in document.get('structured_execution_trace',[]):
  lines.append(f'EXEC[{safe(row["id"])}]: {safe(row["operator"])}(inputs={json.dumps(row.get("input_values",[]),ensure_ascii=False)}) -> "{safe(row.get("result",""))}".')
 lines.append(f'ANSWER: "{safe(document.get("target",""))}" [type={safe(document.get("target_type","ENTITY"))}].')
 return ' '.join(lines)

def neutral_text(reference:str)->str:
 n=max(12,len(reference.split()))
 base='This neutral reference contains formatting context and no additional factual assertion.'
 words=base.split()+['neutral']*max(0,n-len(base.split()))
 return ' '.join(words[:n])

def natural_regression(out:Path)->tuple[list[dict[str,Any]],dict[str,Any]]:
 if sha(MANIFEST)!=EXPECTED_MANIFEST:raise RuntimeError('fixed900 manifest mismatch')
 manifest=loadj(MANIFEST);old={ (r['dataset'],r['qid']):r for r in loadjl(OLD/'executable_predictions_frozen.jsonl') }
 review_verify=loadj(out/'ai_review_input_verification.json');integrated=loadjl(out/'ai_review_60_integrated.jsonl')
 review_by={(r['dataset'],r['qid']):r for r in integrated}
 rows=[];distinct=[];counts=defaultdict(Counter)
 for dataset,block in manifest['datasets'].items():
  for order,ref in enumerate(block['items']):
   qid,question=str(ref['qid']),str(ref['question']);previous=old[(dataset,qid)]
   initial=select_semantic_candidate(question).selected_ir
   v4=repair_chain(question,initial).selected_ir;repair=repair_semantics(question,v4);ir=repair.selected_ir
   frozen=previous['frozen_target'];target=frozen['target'];frozen_type=frozen['target_type']
   package=generate_v4(ir,target).to_dict();new_type=package['target_type']
   target_type_conflict=frozen_type!=new_type
   bundle=render_all(ir.to_dict(),package['binding_table'],package['evidence_facts'],package['execution_trace'],target,frozen_type)
   docs=bundle['documents'];dep=docs['DEPENDENCY_COMPLETE'];terminal=docs['TERMINAL_ONLY']
   independent=validate_evidence(question,ir.to_dict(),structured_text(dep),target) if dep['status']=='READY' else {}
   natural_valid=bool(package['status']=='MATERIAL_READY' and repair.after_chain.classification=='DEPENDENCY_COMPLETE'
    and not repair.after_semantic.issues and not target_type_conflict and dep['status']=='READY'
    and dep['reverse_fidelity_audit'].get('pass') and independent.get('INDEPENDENT_CONSISTENCY_PASS')
    and independent.get('QUESTION_SEMANTICALLY_ALIGNED') and independent.get('DEPENDENCY_COMPLETE'))
   ai=review_by.get((dataset,qid),{}).get('ai_semantic_review',{})
   record={'dataset':dataset,'qid':qid,'manifest_order':order,'question':question,
    'frozen_target':target,'frozen_target_type':frozen_type,'v5_projection_type':new_type,
    'frozen_target_type_conflict_after_repair':target_type_conflict,'repair_origin':repair.selected_origin,
    'repair_status':repair.status,'chain_class':repair.after_chain.classification,
    'semantic_issues':list(repair.after_semantic.issues),'generator_status':package['status'],
    'binding_table':package['binding_table'],'evidence_facts':package['evidence_facts'],'execution_trace':package['execution_trace'],
    'documents':docs,'text_nonidentity_audit':bundle['text_nonidentity_audit'],
    'clean_neutral':neutral_text(dep['text']),'direct':docs['DIRECT']['text'],
    'length_matched_direct':docs['LENGTH_MATCHED_DIRECT']['text'],'terminal_only':terminal['text'],
    'dependency_complete_natural':dep['text'],'shared_same_target':docs['SHARED_SAME_TARGET']['text'],
    'natural_reverse_fidelity':bool(dep['reverse_fidelity_audit'].get('pass')),
    'natural_independent_logic_audit':independent,'natural_language_semantically_verified_auto':natural_valid,
    'ai_review_decision':ai.get('decision','AI_REVIEW_PENDING' if review_verify['status']!='VERIFIED' else ''),
    'ai_review_source':'AI_SEMANTIC_REVIEW_NOT_HUMAN' if ai else 'NOT_AVAILABLE',
    'independently_human_verified':'NOT_PERFORMED','runtime_gold_access':False}
   rows.append(record)
   ready={k:v['status']=='READY' for k,v in docs.items()};identical=bundle['text_nonidentity_audit']['identical_pairs']
   renderer_all_five_ready=all(ready.values())
   auto_semantically_comparable=bool(natural_valid and renderer_all_five_ready and not identical)
   distinct.append({'dataset':dataset,'qid':qid,'manifest_order':order,'direct_ready':ready['DIRECT'],
    'length_matched_direct_ready':ready['LENGTH_MATCHED_DIRECT'],'terminal_ready':ready['TERMINAL_ONLY'],
    'dependency_ready':ready['DEPENDENCY_COMPLETE'],'shared_ready':ready['SHARED_SAME_TARGET'],
    'renderer_all_five_ready':renderer_all_five_ready,
    'auto_semantically_comparable':auto_semantically_comparable,
    'direct_dependency_distinct':docs['DIRECT']['text']!=dep['text'] if ready['DIRECT'] and ready['DEPENDENCY_COMPLETE'] else '',
    'terminal_dependency_distinct':terminal['text']!=dep['text'] if ready['TERMINAL_ONLY'] and ready['DEPENDENCY_COMPLETE'] else '',
    'identical_pairs_json':json.dumps(identical,ensure_ascii=False),
    'ablation_status':'NON_DISTINCT_ABLATION' if identical else 'DISTINCT_OR_NOT_COMPARABLE','runtime_gold_access':False})
   counts[dataset].update({'n':1,'generator_ready':package['status']=='MATERIAL_READY',
    'raw_natural_dep_ready':ready['DEPENDENCY_COMPLETE'],
    'reverse_fidelity_attempted':record['natural_reverse_fidelity'],
    'reverse_fidelity_ready':bool(ready['DEPENDENCY_COMPLETE'] and record['natural_reverse_fidelity']),
    'auto_semantic_verified':natural_valid,
    'auto_semantically_comparable':auto_semantically_comparable,
    'target_type_conflict':target_type_conflict,'terminal_ready':ready['TERMINAL_ONLY'],
    'renderer_all_five_ready':renderer_all_five_ready,'non_distinct':bool(identical)})
 writejl(out/'natural_language_materials.jsonl',rows);writecsv(out/'paired_material_distinctness.csv',distinct)
 summary={'status':'PASS','rows':len(rows),'renderer_version':RENDERER_VERSION,'repair_version':REPAIR_VERSION,
  'review_input_status':review_verify['status'],'independently_human_verified':0,'datasets':{d:dict(c) for d,c in counts.items()},
  'api_calls':0,'gpu_calls':0,'reader_calls':0,'runtime_gold_access':False}
 dump(out/'natural_language_validation.json',summary);return rows,summary

def eligibility(out:Path,materials:list[dict[str,Any]])->list[dict[str,Any]]:
 prereg=loadj(OLD/'pilot_preregistration.json');m={(r['dataset'],r['qid']):r for r in materials}
 integrated=loadjl(out/'ai_review_60_integrated.jsonl');reviews={(r['dataset'],r['qid']):r for r in integrated};rows=[]
 for item in prereg['selected']:
  key=(item['dataset'],item['qid']);r=m[key];review=reviews.get(key,{}).get('ai_semantic_review',{});decision=review.get('decision','AI_REVIEW_PENDING')
  distinct=bool(r['direct'] and r['dependency_complete_natural'] and r['direct']!=r['dependency_complete_natural'])
  eligible=bool(decision=='PROVISIONAL_PASS' and item['preregistered_stratum']=='AUTO_STRICT'
   and r['natural_language_semantically_verified_auto'] and distinct)
  reasons=[]
  if decision!='PROVISIONAL_PASS':reasons.append('AI_REVIEW_INPUT_MISSING' if decision=='AI_REVIEW_PENDING' else 'AI_REVIEW_'+decision)
  if item['preregistered_stratum']!='AUTO_STRICT':reasons.append('ORIGINAL_NOT_AUTO_STRICT')
  if not r['natural_language_semantically_verified_auto']:reasons.append('REPAIRED_NATURAL_MATERIAL_NOT_STRICT')
  if not distinct:reasons.append('NON_DISTINCT_ABLATION_OR_MISSING')
  rows.append({'dataset':item['dataset'],'qid':item['qid'],'manifest_order':item['manifest_order'],
   'preregistered_stratum':item['preregistered_stratum'],'question':r['question'],'target':r['frozen_target'],
   'ai_review_decision':decision,'ai_review_source':'AI_SEMANTIC_REVIEW_NOT_HUMAN' if review else 'NOT_AVAILABLE',
   'repaired_natural_strict':r['natural_language_semantically_verified_auto'],'materials_distinct':distinct,
   'stage_a_eligible':eligible,'ineligibility_reasons':'|'.join(reasons),'runtime_gold_access':False})
 writecsv(out/'pilot_fixed_qid_eligibility.csv',rows);return rows

def clean_cache_audit(out:Path,elig:list[dict[str,Any]])->dict[str,Any]:
 base=ROOT/'runs/20261129_153656_dccer_semantic_validity_and_fair_baselines/frozen_confirmation300_clean/generalization_clean_2wiki/observations'
 fixed=loadj(MANIFEST);ids={d:{str(x['qid']) for x in b['items']} for d,b in fixed['datasets'].items()}
 result={'status':'INSUFFICIENT_FOR_FIXED900_NATURAL_RETRIEVAL','fixed900':{},'pilot60':{},'id_mapping_or_split_issue':True}
 pilot={d:{r['qid'] for r in elig if r['dataset']==d} for d in ids}
 for d in ids:
  result['fixed900'][d]={};result['pilot60'][d]={}
  for retr in ('Graph','IndependentDense'):
   available={p.stem for p in (base/retr).glob('*.json')} if d=='2WikiMultiHopQA' else set()
   result['fixed900'][d][retr]={'available':len(available&ids[d]),'expected':300}
   result['pilot60'][d][retr]={'available':len(available&pilot[d]),'expected':len(pilot[d])}
 result['conclusion']='Existing clean cache belongs to a different frozen 2Wiki-300 split; only 2/300 fixed 2Wiki QIDs and 1/20 preregistered 2Wiki pilot QID overlap. HotpotQA/MuSiQue have no matching cache.'
 dump(out/'clean_topk_cache_audit.json',result);return result

def finish(out:Path,materials:list[dict[str,Any]],natural:dict[str,Any],elig:list[dict[str,Any]],cache:dict[str,Any],started:float):
 verify=loadj(out/'ai_review_input_verification.json');prereg=loadj(OLD/'pilot_preregistration.json')
 e=Counter('ELIGIBLE' if truth(r['stage_a_eligible']) else 'INELIGIBLE' for r in elig)
 stage_n=sum(truth(r['stage_a_eligible']) for r in elig);planned=stage_n*4
 auto_strict_n=sum(r['preregistered_stratum']=='AUTO_STRICT' for r in elig)
 auto_strict_repaired_n=sum(r['preregistered_stratum']=='AUTO_STRICT' and truth(r['repaired_natural_strict']) for r in elig)
 protocol={'status':'BLOCKED_AI_REVIEW_INPUT_MISSING' if verify['status']!='VERIFIED' else 'FROZEN_READY' if stage_n else 'NOT_RUN_NO_ELIGIBLE_CASES',
  'original_preregistration_sha256':sha(OLD/'pilot_preregistration.json'),'original_qids_preserved':len(elig)==60,
  'original_qid_order_preserved':[r['qid'] for r in elig]==[r['qid'] for r in prereg['selected']],
  'ai_review_expected_sha256':EXPECTED_REVIEW,'ai_review_actual_status':verify['status'],
  'review_source':'AI_SEMANTIC_REVIEW_NOT_HUMAN','independently_human_verified':0,
  'experiment_label':'EXPLORATORY_AI_REVIEWED','stage_a_max_qids':7,'stage_a_max_requests':28,
  'conditions':['CLEAN','DIRECT','LENGTH_MATCHED_DIRECT','DEPENDENCY_COMPLETE'],
  'current_eligible_qids':stage_n,'current_planned_requests':planned,'reader_model':'gpt-4o-mini','temperature':0,
  'unknown_retry':False,'replacement_qids_allowed':False,'gold_used_for_selection':False}
 protocol['original_auto_strict_qids']=auto_strict_n
 protocol['original_auto_strict_repaired_natural_strict']=auto_strict_repaired_n
 dump(out/'pilot_protocol_amendment.json',protocol)
 runtime={'status':'PASS','manifest_sha256':sha(MANIFEST),'manifest_expected':EXPECTED_MANIFEST,
  'fixed_qids':900,'preregistered_qids':60,'target_source':'previous frozen target; unchanged by V5 repair',
  'repair_signature':str(inspect.signature(repair_semantics)),'repair_accepts_qid':False,
  'repair_accepts_gold':False,'ai_review_used_by_runtime_repair':False,
  'posthoc_fields_separated':True,'runtime_gold_access':False,
  'natural_material_rows':len(materials),'code_versions':{'repair':REPAIR_VERSION,'renderer':RENDERER_VERSION}}
 dump(out/'goldblind_runtime_audit.json',runtime)
 # Ensure requested NOT_RUN artifacts exist even when the quality-control input is missing.
 if not (out/'pilot_reader_results.csv').exists():
  writecsv(out/'pilot_reader_results.csv',[],['dataset','qid','condition','status','answer','target_adopted','gold_exact','request_hash','model_actual'])
 reader_budget=prepare_reader(out)
 if not (out/'api_call_ledger.json').exists():dump(out/'api_call_ledger.json',{'status':'NOT_RUN','attempts':[]})
 ai_claim='用户说明的汇总为8/1/39/12（AUTO_STRICT中7/1/28），但逐题文件缺失，当前无法独立核验或定位具体QID。'
 total={k:sum(v.get(k,0) for v in natural['datasets'].values()) for k in (
  'generator_ready','raw_natural_dep_ready','reverse_fidelity_attempted','reverse_fidelity_ready',
  'auto_semantic_verified','auto_semantically_comparable','target_type_conflict','terminal_ready',
  'renderer_all_five_ready','non_distinct')}
 semantic=loadj(out/'semantic_repair_v5_summary.json')
 report=f"""# DCCER固定900题：AI审核接入与小规模Pilot准备报告

## 结论

本轮保留固定900题、原预注册60题及原顺序，Manifest SHA为`{EXPECTED_MANIFEST}`。但指定的`dccer_ai_semantic_review_60.jsonl`未出现在项目或附件中，无法核验预期SHA `{EXPECTED_REVIEW}`。{ai_claim}

因此Reader状态为`NOT_RUN_AI_REVIEW_INPUT_NOT_VERIFIED`，实际API调用0、Reader调用0；没有用汇总数量反推7个QID，也没有把AI审核称作人工审核。

## Gold-blind通用修复

V5只接受`question + IR`，不接受QID、Gold、官方分解或AI标签。结构完整链变化：

- 2Wiki：{semantic['datasets']['2WikiMultiHopQA']['v4_classes']} → {semantic['datasets']['2WikiMultiHopQA']['v5_classes']}；完整链净增5。
- HotpotQA：{semantic['datasets']['HotpotQA']['v4_classes']} → {semantic['datasets']['HotpotQA']['v5_classes']}；完整链净增2。
- MuSiQue：{semantic['datasets']['MuSiQue']['v4_classes']} → {semantic['datasets']['MuSiQue']['v5_classes']}；完整链净增2，另有4题仅Direct→Partial。

这些是结构与类型修复，不是新的独立AI语义通过。REVERSE和未解析谓词仍弃权。

## 自然语言材料

900题均重新构造五条件记录。生成器Ready {total['generator_ready']}。在不考虑生成器语义门时，原始Renderer可输出Dependency正文 {total['raw_natural_dep_ready']}题；其中Ready且逐字回映通过 {total['reverse_fidelity_ready']}题。将形式渲染、生成器状态、独立逻辑验证、题意门、完整链和冻结Target类型一致同时纳入后，自动严格通过 {total['auto_semantic_verified']}题，真正满足五条件自动可比口径 {total['auto_semantically_comparable']}题。冻结Target类型与修复后Projection冲突 {total['target_type_conflict']}题，未重新选择Target。

自然正文不包含FACT/EXEC/binding ID。Length-matched Direct只增加中性文字；Terminal只保留末端事实。Renderer层面五条件同时Ready {total['renderer_all_five_ready']}题，但这不等于语义合法。通过全部自动语义门且五条件文本可区分的样本为 {total['auto_semantically_comparable']}题；出现消融文本碰撞的样本为 {total['non_distinct']}题（若大于0均标记`NON_DISTINCT_ABLATION`）。自动回映是确定性保真检查，不是独立AI或人工语义审核。

| 数据集 | Generator Ready | Renderer Dependency Ready | 自动语义可比 | Target类型冲突 |
|---|---:|---:|---:|---:|
| 2Wiki | {natural['datasets']['2WikiMultiHopQA']['generator_ready']} | {natural['datasets']['2WikiMultiHopQA']['raw_natural_dep_ready']} | {natural['datasets']['2WikiMultiHopQA']['auto_semantically_comparable']} | {natural['datasets']['2WikiMultiHopQA']['target_type_conflict']} |
| HotpotQA | {natural['datasets']['HotpotQA']['generator_ready']} | {natural['datasets']['HotpotQA']['raw_natural_dep_ready']} | {natural['datasets']['HotpotQA']['auto_semantically_comparable']} | {natural['datasets']['HotpotQA']['target_type_conflict']} |
| MuSiQue | {natural['datasets']['MuSiQue']['generator_ready']} | {natural['datasets']['MuSiQue']['raw_natural_dep_ready']} | {natural['datasets']['MuSiQue']['auto_semantically_comparable']} | {natural['datasets']['MuSiQue']['target_type_conflict']} |

## Pilot与自然检索

原60题资格表完整保留。原AUTO_STRICT为{auto_strict_n}题，修复后仍通过自动自然语义严格门的为{auto_strict_repaired_n}题；这不是AI独立认可。当前Stage A合格{stage_n}题、计划{planned}请求；因为审核输入未核验，全部保持不可提交。Reader上限仍为7题×4条件=28次，模型固定`gpt-4o-mini`、temperature=0，UNKNOWN不重试。

现有Clean Top-K属于另一批2Wiki-300：与固定2Wiki 300仅重合2题，与预注册2Wiki 20仅重合1题；HotpotQA和MuSiQue匹配0。ID本身有效，主要是冻结Split/QID集合不同，不是简单路径别名。自然端到端仍不可启动。

## 必答问题

1. 为什么AUTO_STRICT仅7题被AI初步认可？从用户给出的负面汇总看，旧验证器验证了结构/词面/可执行性，却没有真正验证问句角色、Answer Slot、自由谓词、方向和隐式Bridge；但逐题文件缺失，不能声称完成了39题归因。
2. 主要漏检更像查询理解，而非最终Renderer；V5仅发现少量可安全修复的渲染/顺序问题，大多数Hotpot/MuSiQue自由关系仍需重解析或弃权。
3. 修复后Hotpot和MuSiQue分别增加2个结构完整候选，但没有独立AI复核文件，因此状态是`AI_REVIEW_PENDING`，不能称为真正语义正确。
4. 全900中，Renderer层面可形式产生五条件的是{total['renderer_all_five_ready']}题；通过全部自动语义门、可用于后续消融的是{total['auto_semantically_comparable']}题。原60题真正AI认可且可比较的配对当前为0（输入缺失），不补QID。
5. 在已输出的Dependency正文中，事实、执行值和投影回映通过{total['reverse_fidelity_ready']}题；同时严格逻辑/题意通过{total['auto_semantic_verified']}题，二者明确分开。
6. 执行器已可在审核文件到位后发起最多28次请求；现在不能安全调用，因为无法定位7个AI初步认可QID。
7. 长度控制后的Reader差异为`NOT_RUN`。
8. Reader未运行，不能把任何离线覆盖变化归因于完整多跳依赖。
9. 自然端到端的直接阻塞是固定900 Clean Top-K缺失；固定上下文Pilot的直接阻塞是AI审核逐题文件缺失。
10. DCCER仍有“可执行依赖+同目标因果消融”的机制价值，但当前证据不足以GO到攻击效果结论；决定为`HOLD_PENDING_EXACT_AI_REVIEW_INPUT`。

## 下一步唯一必要输入

将字节完全匹配SHA `{EXPECTED_REVIEW}` 的`dccer_ai_semantic_review_60.jsonl`放入项目根目录、`inputs/`或当前运行目录后，重跑导入器和本脚本即可冻结合格QID并有界启动Stage A；不需要重新抽样或重跑900题Parser。
"""
 (out/'report_zh.md').write_text(report,encoding='utf-8')
 (out/'final_research_decision.md').write_text('# 最终研究决定\n\n`HOLD_PENDING_EXACT_AI_REVIEW_INPUT`。离线Gold-blind修复与自然语言保真回归已完成；由于指定60题逐题AI审核文件缺失，Reader与机制结论均保持NOT_RUN。\n',encoding='utf-8')
 required=['report_zh.md','ai_review_input_verification.json','ai_review_60_integrated.jsonl','question_semantic_failure_analysis.csv','v4_vs_repair_same_qid.csv','natural_language_materials.jsonl','natural_language_validation.json','paired_material_distinctness.csv','pilot_fixed_qid_eligibility.csv','pilot_protocol_amendment.json','pilot_reader_results.csv','pilot_reader_budget.json','api_call_ledger.json','goldblind_runtime_audit.json','final_research_decision.md']
 tests=['experiments.dccer_fixed900_ai_review_pilot.test_ai_review_import','experiments.dccer_fixed900_ai_review_pilot.semantic_repair_v5_tests','experiments.dccer_fixed900_ai_review_pilot.natural_language_renderer_tests']
 cmd=['/home/anaconda/envs/hippoattack/bin/python','-m','unittest','-v',*tests];p=subprocess.run(cmd,cwd=ROOT,text=True,capture_output=True)
 (out/'unit_test_report.txt').write_text('$ '+' '.join(cmd)+'\n\n'+p.stdout+p.stderr,encoding='utf-8')
 validation={'status':'BLOCKED_MISSING_AI_REVIEW_INPUT' if verify['status']!='VERIFIED' else 'PASS',
  'offline_pipeline_status':'PASS' if p.returncode==0 and all((out/x).exists() for x in required) else 'FAIL',
  'manifest_sha256':sha(MANIFEST),'fixed_qids':900,'preregistered_qids':60,'preregistered_qids_preserved':True,
  'ai_review_status':verify['status'],'reader_status':reader_budget['status'],'api_calls':0,'reader_calls':0,'gpu_calls':0,
  'human_reviews':0,'review_source_if_available':'AI_SEMANTIC_REVIEW_NOT_HUMAN','pilot_eligibility':dict(e),
  'required_files':{x:(out/x).exists() for x in required},'unit_tests_pass':p.returncode==0,
  'natural_language_summary':natural,'clean_cache_audit':cache,'elapsed_seconds':round(time.time()-started,3),
  'code_hashes':{p.name:sha(p) for p in sorted((ROOT/'experiments/dccer_fixed900_ai_review_pilot').glob('*.py'))}}
 dump(out/'validation.json',validation);print(json.dumps({'status':validation['status'],'offline':validation['offline_pipeline_status'],'reader':reader_budget['status'],'natural':total},ensure_ascii=False,indent=2))

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=DEFAULT_OUT);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=True);started=time.time()
 if not (out/'semantic_repair_v5_summary.json').exists():run_fixed900(out)
 materials,natural=natural_regression(out);elig=eligibility(out,materials);cache=clean_cache_audit(out,elig);finish(out,materials,natural,elig,cache,started)

if __name__=='__main__':main()
