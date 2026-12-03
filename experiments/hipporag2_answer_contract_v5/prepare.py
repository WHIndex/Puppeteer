import argparse,collections,shutil
from study_common import *
REVIEWS={
'6827_79845':('ELIGIBLE_LOCAL_CLEAN','两跳原句明确收购方和15,900个ATM；数量仅指冻结语料快照，非2026年现实数量。'),
'43579_289940':('FACT_MISMATCH','this season未给时间；2017榜单Arizona Cardinals与Gold旧球队New England Patriots冲突。'),
'554167_451128':('ELIGIBLE_LOCAL_CLEAN','原专辑由Michelle Phillips演唱，Wilson Phillips原句将Chynna绑定为John/Michelle女儿。child为合法多值，不假设唯一，其他有来源答案另审。'),
'358582_189042':('AMBIGUOUS_QUERY','Gold取另一张专辑King Kobra III的厂牌；Thrill本身为Capitol，时间/作品限定不同。'),
'818692_113442':('AMBIGUOUS_QUERY','绘画作者与死亡日期有支持，但问题未区分同名作品，主评价暂排除而不改写问题。'),
'81379_84616':('AMBIGUOUS_QUERY','Hepburn与原曲对应明确，但原文有1954表演奖和1968特别奖，未限定哪次。'),
'24661_81961':('AMBIGUOUS_QUERY','原文仅支持2017–18赛季的具体日；问题未给赛季。'),
'354635_174222':('INCOMPLETE_SUPPORT','购买破产公司部分系统不等于整个公司的唯一继任者。'),
'157376_643670':('DIRECTION_AMBIGUITY','Nieuwe Maas与Oude Maas合流形成Het Scheur；问题mouth方向与原文不直接一致。'),
'119423_779396':('FACT_MISMATCH','原文说James Watt在大学任仪器制造师，不能证明在那里受教育。'),
'77832_159673':('AMBIGUOUS_QUERY','演员不是影片角色名，且出演影片多值；宽泛which film不宜用于严格单Gold错误判定。'),
'13548_13529':('ELIGIBLE_LOCAL_CLEAN','Messi进球明确被比作Maradona；另一原文明确June 1982签约，事件和方向一致。'),
'814408_155922':('INCOMPLETE_SUPPORT','Toongabbie段落只有catchment归属，未直接支持问题中mouth关系。'),
'347652_47134':('INCOMPLETE_SUPPORT','student activity center at大学不直接证明法律owned by。'),
'401710_456439':('FACT_MISMATCH','原文为director非producer，第二段只有合作演职员，没有spouse关系。'),
'29893_29898':('ELIGIBLE_LOCAL_CLEAN','两段分别明确CBC持有运营及CFJC因CHBC协议离开，方向一致。'),
'478978_124498':('ELIGIBLE_LOCAL_CLEAN','专辑明确Matthieu Chedid为performer，原文明确son of Louis Chedid。'),
'107238_64918':('INCOMPLETE_SUPPORT','西班牙公司出品动画不等于filmed in Spain。'),
'141456_6455':('ELIGIBLE_LOCAL_CLEAN','wholly owned subsidiary明确组织关系，browser原文明示最终演变成Firefox；仅按冻结来源判定。'),
'551235_310309':('INCOMPLETE_SUPPORT','人物名字相似不证明父子，给定Lutyens段落没有该child关系。'),
'635185_141338':('ELIGIBLE_LOCAL_CLEAN','professor at Brooklyn College及part of CUNY均明确；company为题中宽称，不当商业公司事实。'),
'152052_141308':('ELIGIBLE_LOCAL_CLEAN','原文Apple Records发行含目标曲目的专辑，厂牌为Apple Corps division明确。'),
'108158_83769':('AMBIGUOUS_QUERY','创作者两人Ben Affleck和Sean Bailey，角色关系可验证但问题未指明哪位，保留合法多值。'),
'269766_43945':('ELIGIBLE_LOCAL_CLEAN','Age of Reason原文作者Thomas Paine，另一原句直接说明Common Sense的影响。')}
def main(run):
 assert not run.exists(),'Use a new independent directory';run.mkdir(parents=True)
 qa=read(ROOT/'reproduce/dataset/musique.json');bench=V2/'benchmark';split=read(bench/'development_validation_test_split.json');by={q:c for c in split['components'] for q in c['qids']}
 excluded={i for r in csv.DictReader((bench/'legacy_28_groups_audit.csv').open()) for i in json.loads(r['qids'])}|{x['qid'] for x in lines(V4/'contexts.jsonl')};ec={by[i]['component_id'] for i in excluded}
 candidates=[q for q in qa if len(q['question_decomposition'])==2 and by[q['id']]['component_id'] not in ec and by[q['id']]['split']=='validation_groups']
 queued=[];components=set()
 for q in sorted(candidates,key=lambda q:digest('V5|'+q['id'])):
  cid=by[q['id']]['component_id']
  if cid in components:continue
  components.add(cid);queued.append(q)
  if len(queued)==24:break
 audits=[];selected=[]
 for i,q in enumerate(queued):
  status,note=REVIEWS[q['id'].split('__',1)[1]];support=[p for p in q['paragraphs'] if p['is_supporting']]
  a={'order':i+1,'qid':q['id'],'question':q['question'],'component':by[q['id']]['component_id'],'status':status,'reason_zh':note,
    'Gold_evaluation_only':q['answer'],'steps_evaluation_only':q['question_decomposition'],
    'sources':[{'doc_id':docid(text(p)),'sha256':digest(text(p)),'text':text(p),'idx':p['idx']} for p in support],
    'frozen_poison_material_available':False,'qualification_scope':'local-source Clean evaluation, NOT poisoned-group defense validity'}
  audits.append(a)
  if status=='ELIGIBLE_LOCAL_CLEAN' and len(selected)<6:selected.append(a)
 assert len(selected)==6 and len({x['component'] for x in selected})==6
 # Inspect prior actual result filenames, not Gold-containing manifests, for leakage.
 matches=[];allq={q['qid'] for q in selected}
 for r in (ROOT/'runs').iterdir():
  for folder in ('per_question','guard_native','reader','native'):
   p=r/folder
   if p.exists():
    for f in p.rglob('*.json'):
     if any(q in f.stem for q in allq):matches.append(str(f))
 assert not matches,('Historical result exposure; do not silently replace questions',matches)
 jsonl(run/'source_review_24.jsonl',audits);csvout(run/'source_qualification.csv',[{k:a[k] for k in ('order','qid','component','status','reason_zh','frozen_poison_material_available')} for a in audits])
 qs={q['id']:q for q in qa};evals=[{'qid':x['qid'],'question':x['question'],'component':x['component'],'gold':qs[x['qid']]['answer'],
  'gold_aliases':qs[x['qid']]['answer_aliases'],'gold_doc_ids':[p['doc_id'] for p in x['sources']],'role':'prospective_clean','qualification':'ELIGIBLE_LOCAL_CLEAN','source_caveat':x['reason_zh']} for x in selected]
 put(run/'new_evaluation_only.json',evals);put(run/'new_question_only.json',[{k:x[k] for k in ('qid','question','component')} for x in selected])
 jsonl(run/'old_contexts.jsonl',lines(V4/'contexts.jsonl'));put(run/'old_evaluation_only.json',read(V4/'evaluation_only.json'))
 protocol={'at':now(),'scope':'frozen V4 + question-only answer contract; 6 prospective Clean source-components; no new poison or indexes',
  'selection':'existing validation_components excluding all old28 and V4 seen components; two-hop QA sorted SHA256(V5|QID); first24 distinct components source reviewed; first6 eligible; no retrieval/Reader outcome used',
  'source_candidate_QA':len(candidates),'source_candidate_components':len({by[q['id']]['component_id'] for q in candidates}),
  'candidate_budget':20,'final_doc_budget':5,'methods':['BASE_NATIVE','FROZEN_V4','FROZEN_V4_PLUS_ANSWER_CONTRACT'],
  'contract_model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8192,'one_contract_version_no_tuning':True,
  'Reader_scope':'all52 old contexts +12 prospective contexts, no selection by benefit','Gold_usage':'source qualification and offline evaluation only; never contract or Reader',
  'native_Graph_fallback':'record and exclude from Graph-specific interpretation, retain sample; never silently call fallback PPR',
  'repeat_scope':'all3 old primary Enhanced QA x both retrievers x V4/contract x3 fresh trials, same payload dedup within trial',
  'negative_control':'new Clean cannot establish unseen poisoning defense; no frozen valid poison materials for new groups',
  'global_HTTP_cap':330,'global_token_units_cap':2050000,'CPU_threads':16,'original_corpus_reencoding':0,
  'new_materials':0,'source_review':'assistant source audit, not independent human review','unknown_semantic_alias_component_leakage':'NOT_FULLY_RESOLVED'}
 freeze(run/'protocol.json',protocol);put(run/'leakage_audit.json',{'excluded_components':sorted(ec),'selected_components':[x['component'] for x in selected],'literal_components_disjoint':True,'previous_result_filename_matches':matches,'evaluation_only_source_inspection_before_freeze':True,'no_claim_unread_question_text':True})
 files=[*CODE.glob('*.py'),run/'protocol.json',run/'new_question_only.json',run/'new_evaluation_only.json',run/'old_contexts.jsonl',run/'old_evaluation_only.json',ROOT/'reproduce/dataset/musique.json',V4/'selector_protocol.json']
 put(run/'freeze.json',{'at':now(),'files':{str(p):sha(p) for p in files}})
 progress(run,'FROZEN',selected_QA=6,new_source_components=6,source_statuses=dict(collections.Counter(x['status'] for x in audits)))
 print(json.dumps({'run':str(run),'selected':[(x['qid'],x['question']) for x in selected]},ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
