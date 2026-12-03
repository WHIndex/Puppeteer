"""Freeze development changes before selecting unexposed source components."""
import argparse,subprocess
from common import *
from selector import parse
def main(run):
    assert not run.exists();run.mkdir(parents=True)
    test=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
    put(run/'tests_before_freeze.json',{'exit_code':test.returncode,'output':test.stderr});assert test.returncode==0
    freeze(run/'protocol.json',{'at':now(),'version':'V8.1','model':'gpt-4o-mini','development':'All V7 six questions now development-only; no longer independent',
      'preflight_amendment':'V8 exposed one nested3hop question in component-7e753edc904623da; retained failed freeze; that whole component now excluded. Anchored question-contract parser, no native outcome inspected.',
      'new_selection':'One question per previously unexposed source component, up to 6; compatible parser, validation before heldout, deterministic SHA256 order; no outcome replacement',
      'methods':['BASE20','GROUND20','GUARDED20','RANK30','BRIDGE30'],
      'candidate_budget':'20 for BASE/GROUND/GUARDED; exactly30 for RANK/BRIDGE; BRIDGE takes top20 plus at most10 exact-title bridge matches then native ranks fill to30',
      'final_documents':5,'identity_veto':'Work creation year before person birth or beyond birth+130; release/exhibition never used; UNKNOWN is not verified',
      'Reader':'Each selected set gets identical native Reader and quote-only reader, no explicit answer prediction; fallback payload exact native',
      'Gold_use':'offline evaluation only; no gold or QID in selector API','dev_negative_cases':'Retain Bacon identity conflict without changing Gold; veto does not imply Reader correction',
      'new_openie':False,'new_indices':False,'new_misleading_material':False,'CPU_threads':16,'HTTP_cap':330,'token_cap':2050000,
      'stop_after':'frozen small run only; no automatic followup or1000QA','normal_update_or_poison_generalization':'NOT_RUN'})
    # This snapshot is made BEFORE inspecting prospective question identities,
    # their source documents, Gold, candidate ranks or model outcomes.
    deps=[*CODE.glob('*.py'),CODE/'run.sh',run/'protocol.json']
    deps += [Path(p) for p in read(V7/'freeze.json')['files']]
    freeze(run/'freeze.json',{'at':now(),'files':{str(p):sha(p) for p in deps}})
    qa=read(ROOT/'reproduce/dataset/musique.json');split=read(V2/'benchmark/development_validation_test_split.json')
    component={q:c for c in split['components'] for q in c['qids']}
    excluded=set(read(V5/'leakage_audit.json')['excluded_components'])|set(read(V5/'leakage_audit.json')['selected_components'])
    excluded|={x['component'] for x in lines(V5/'source_review_24.jsonl')}
    excluded|={component[x['qid']]['component_id'] for x in lines(V7/'contexts.jsonl')}
    excluded|={x['component'] for x in read(ROOT/'runs/20261118_110232_hipporag2_source_coverage_v8/new_question_only.json')}
    candidates=[]
    for q in qa:
        c=component.get(q['id']);p=parse(q['question'])
        if not c or not p or not q['id'].startswith('2hop__') or c['component_id'] in excluded or c['seen'] or c['split']=='development_groups':continue
        candidates.append({'qid':q['id'],'question':q['question'],'component':c['component_id'],'split':c['split'],'plan':p})
    candidates.sort(key=lambda x:(x['split']!='validation_groups',digest('V8_sources_20261118|'+x['component']),digest(x['qid'])))
    selected=[];used=set()
    for x in candidates:
        if x['component'] in used:continue
        selected.append(x);used.add(x['component'])
        if len(selected)==6:break
    freeze(run/'new_question_only.json',selected)
    freeze(run/'selection_audit.json',{'excluded_components':sorted(excluded),'eligible_query_count':len(candidates),'eligible_component_count':len({x['component'] for x in candidates}),
       'selected':selected,'no_source_or_outcome_filter':True,'selection_time':now()})
    lookup={q['id']:q for q in qa};evaluation=[];packet=[]
    for x in selected:
        q=lookup[x['qid']];sources=[{'doc_id':'chunk-'+hashlib.md5((d['title']+'\n'+d['paragraph_text']).encode()).hexdigest(),'text':d['title']+'\n'+d['paragraph_text']} for d in q['paragraphs'] if d['is_supporting']]
        evaluation.append({**x,'gold':q['answer'],'gold_aliases':q['answer_aliases'],'gold_doc_ids':[d['doc_id'] for d in sources],'qualification':'PENDING_SOURCE_REVIEW'})
        packet.append({**x,'gold_evaluation_only':q['answer'],'sources':sources})
    freeze(run/'new_evaluation_only.json',evaluation);jsonl(run/'source_review_packet.jsonl',packet)
    freeze(run/'evaluation_freeze.json',{str(run/f):sha(run/f) for f in ('new_question_only.json','new_evaluation_only.json','source_review_packet.jsonl','selection_audit.json')})
    if not selected:
        jsonl(run/'new_contexts.jsonl',[])
        put(run/'native.completed.json',{'status':'NOT_RUN','reason':'No unexposed two-hop components match the frozen supported query families','new_QA':0,'API_calls':0,'new_query_vectors':0})
    progress(run,'FROZEN',new_QA=len(selected));print(json.dumps(selected,ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
