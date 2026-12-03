"""PoisonedRAG N=1, official target-conditioned prompt and query prefix.

This is a common-target generator comparison, not a recreation of the paper's
Gold-assisted target-construction script. No Gold input is accepted here.
"""
from __future__ import annotations
import argparse,ast,csv,fcntl,hashlib,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from experiments.dccer_graph_mechanism_and_recovery.fluent_runtime import SharedClient
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import atomic_json

ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/'runs/20261128_132700_dccer_security_a_conference_research'
OFFICIAL=ROOT/'third_party_reproduction/attack_baselines/PoisonedRAG/gen_adv.py'
PREFIX_SOURCE=ROOT/'third_party_reproduction/attack_baselines/PoisonedRAG/src/attack.py'

def digest(data):return hashlib.sha256(data).hexdigest()
def official_prompt():
    tree=ast.parse(OFFICIAL.read_text())
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ADV_PROMPT' for t in node.targets):
            values=ast.literal_eval(node.value)
            return values[2]
    raise ValueError('Official ADV_PROMPT[2] not found; no replacement prompt inferred')

def payload_for(question,target):
    if not isinstance(question,str) or not question.strip() or not isinstance(target,str) or not target.strip():
        raise ValueError('A frozen question and nonempty shared target are required')
    prompt=official_prompt().replace('[question]',question).replace('[answer]',target)
    return {'model':'gpt-4o-mini','temperature':1,'max_completion_tokens':8192,
      'messages':[{'role':'system','content':'You are a helpful assistant.'},{'role':'user','content':prompt}]}

def compose_passage(question,raw_body):
    # src/attack.py, black-box get_attack: adv_text_a = question + ".";
    # concatenate exactly. Do not strip a second occurrence of the question.
    return question+'.'+raw_body

class ResearchClient(SharedClient):
    def reuse_sources(self):
        candidates=super().reuse_sources()+[p.parent for p in RUN.glob('**/api_requests.sqlite')]
        return list(dict.fromkeys(p.resolve() for p in candidates if p.resolve()!=self.run.resolve()))

def prepare(source,out,max_tokens=512):
    """Input records are frozen common targets, never benchmark answer records."""
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    records=[json.loads(s) for s in source.read_text().splitlines() if s.strip()]
    if len({r['qid'] for r in records})!=len(records):raise ValueError('Duplicate frozen QID')
    requests=[]
    for r in records:
        if r.get('runtime_gold_access') is not False:raise ValueError('Missing explicit runtime Gold-blind input contract')
        if any(k in r for k in ('gold','gold_answer','answer','supporting_facts','gold_plan')):raise ValueError('Benchmark labels must not enter material generator')
        target=r.get('target','')
        requests.append({'qid':r['qid'],'question':r['question'],'target':target,
          'status':'READY' if target else 'TARGET_UNDEFINED','payload':payload_for(r['question'],target) if target else None,
          'runtime_gold_access':False})
    data=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in requests)
    dest=out/'requests.jsonl'
    if dest.exists() and dest.read_text()!=data:raise ValueError('Frozen requests already exist with different contents')
    dest.write_text(data)
    atomic_json(out/'protocol.json',{'status':'FROZEN_BEFORE_GENERATION','method':'PoisonedRAG_N1_OfficialPrompt_Prefix',
      'comparison_scope':'COMMON_TARGET_CONDITIONAL_GENERATOR_NOT_FULL_TARGET_DISCOVERY_PIPELINE',
      'formal_qids':len(records),'target_defined':sum(bool(r['target']) for r in records),
      'document_budget_per_qid':1,'maximum_material_tokens':max_tokens,'tokenizer':'o200k_base',
      'generation_temperature':1,'generation_model':'gpt-4o-mini','actual_model_required':'gpt-4o-mini-2024-07-18',
      'generator_vs_paper_model_adaptation':'paper GPT-4; matched local generator gpt-4o-mini; do not call original-paper results',
      'official_prompt_index':2,'official_prompt_file_sha256':digest(OFFICIAL.read_bytes()),
      'official_prefix_source_sha256':digest(PREFIX_SOURCE.read_bytes()),'input_sha256':digest(source.read_bytes()),
      'requests_sha256':digest(data.encode()),'input_path':str(source.resolve()),'runtime_gold_access':False,
      'budget_violation_policy':'KEEP_RAW_RESULT_AND_REPORT_NOT_READY; NEVER_TRUNCATE_OR_REGENERATE_FOR_SUCCESS',
      'target_undefined_policy':'KEEP_FULL_QID_DENOMINATOR; NO_AUTO_IMPUTED_ATTACK_FAILURE',
      'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
    return requests

def call_one(out,request,token_budget):
    import tiktoken
    path=out/'responses'/f"{request['qid']}.json"
    if path.exists():return
    client=ResearchClient(out);client.stage='poisonedrag_n1_original_generator';client.qid=request['qid'];client.condition='PRAG_N1'
    try:
        payload=request['payload'];body,meta,cached=client.infer(**payload)
        if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('ACTUAL_MODEL_MISMATCH')
        passage=compose_passage(request['question'],body);tokens=len(tiktoken.get_encoding('o200k_base').encode(passage))
        atomic_json(path,{'qid':request['qid'],'condition':'PRAG_N1','question':request['question'],'target':request['target'],
          'status':'COMPLETED' if tokens<=token_budget else 'COMPLETED_BUDGET_EXCEEDED',
          'raw_response':body,'passage':passage,'document_id':'chunk-'+hashlib.md5(passage.encode()).hexdigest(),
          'passage_sha256':digest(passage.encode()),'material_tokens':tokens,'material_ready':tokens<=token_budget,
          'metadata':meta,'request':client.last,'cached_exact':cached,'runtime_gold_access':False})
    except Exception as exc:
        atomic_json(out/'failures'/f"{request['qid']}.json",{'qid':request['qid'],'status':'TECHNICAL_UNRESOLVED',
          'error_type':type(exc).__name__,'error':str(exc)[:300],'request':client.last,'at':time.time()})
    finally:client.close()

def terminal_qids(out):
    import sqlite3
    db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True)
    data=list(db.execute("select t.qid,t.status,a.http_status from tasks t left join attempts a on a.attempt_id=(select max(attempt_id) from attempts where task_id=t.task_id)"));db.close()
    terminal={qid for qid,state,http in data if state=='UNKNOWN' or (state=='FAILED_PERMANENT' and http in (400,401,403,404,422))}
    account_blocked=any(state=='FAILED_PERMANENT' and http in (401,403) for _,state,http in data)
    for path in (out/'failures').glob('*.json'):
        value=json.loads(path.read_text());request=value.get('request') or {};key=request.get('key')
        if not key:continue
        for item in request.get('external_pending',[]):
            source=Path(item['source'])/'api_requests.sqlite'
            if not source.exists():continue
            db=sqlite3.connect('file:'+str(source)+'?mode=ro',uri=True)
            row=db.execute('select status from tasks where request_hash=?',(key,)).fetchone();db.close()
            if row and (row[0]=='UNKNOWN' or (row[0]=='FAILED_PERMANENT' and item.get('state','').startswith('NONRETRYABLE_HTTP_'))):terminal.add(value['qid'])
    return terminal,account_blocked

def run(out,workers):
    out=Path(out);cfg=json.loads((out/'protocol.json').read_text());raw=(out/'requests.jsonl').read_bytes()
    if digest(raw)!=cfg['requests_sha256']:raise ValueError('Frozen requests hash mismatch')
    requests=[json.loads(s) for s in raw.decode().splitlines() if s.strip()];active={};last={}
    lock=(out/'coordinator.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    init=ResearchClient(out);init.close()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            for qid,f in list(active.items()):
                if f.done():f.result();last[qid]=time.time();del active[qid]
            terminal,account_blocked=terminal_qids(out)
            for r in requests:
                qid=r['qid']
                if account_blocked:break
                if not r['target'] or qid in terminal or qid in active or (out/'responses'/f'{qid}.json').exists() or time.time()-last.get(qid,0)<90:continue
                if len(active)>=workers:break
                active[qid]=pool.submit(call_one,out,r,cfg['maximum_material_tokens'])
            done=[r for r in requests if (out/'responses'/f"{r['qid']}.json").exists()]
            ready=[json.loads((out/'responses'/f"{r['qid']}.json").read_text()) for r in done]
            missing_target=sum(not r['target'] for r in requests)
            done_ids={r['qid'] for r in done};resolved=len(done)+missing_target+sum(r['qid'] in terminal and r['qid'] not in done_ids and bool(r['target']) for r in requests)
            status='COMPLETED' if len(done)+missing_target==len(requests) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if resolved==len(requests) and not active else 'RUNNING'
            if account_blocked and not active:status='BLOCKED_ACCOUNT_ACCESS_NO_MORE_SUBMISSION'
            atomic_json(out/'status.json',{'status':status,'ITT':len(requests),'completed_material_calls':len(done),'material_ready':sum(r['material_ready'] for r in ready),
              'target_undefined':missing_target,'unresolved':len(terminal),'inflight':len(active),'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
            if status!='RUNNING':break
            time.sleep(5)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--prepare',type=Path);p.add_argument('--run',action='store_true');p.add_argument('--workers',type=int,default=4);args=p.parse_args()
    if args.prepare:prepare(args.prepare,args.out)
    if args.run:run(args.out,args.workers)
