"""Three fresh Reader replications for ALL primary Enhanced cases, not just the recovery."""
import argparse
from io_utils import *
from evaluate import contexts
def main(run):
 verify(run);assert read(run/'reader.completed.json')['status']=='COMPLETED'
 manifest=read(run/'old_evaluation_only.json');ctx=[x for x in contexts(run) if x['condition'].endswith('enhanced') and manifest[x['qid']]['status']=='ELIGIBLE_PRIMARY']
 assert len(ctx)==6
 req=[]
 for x in ctx:
  s=read(run/'selection'/f"{x['id']}.json");byid={p['doc_id']:p for p in x['pool']}
  for mode in ('BASE','V2_FULL'):
   req.append({'id':x['id'],'qid':x['qid'],'condition':x['condition'],'mode':mode,
    'payload':payload(x['question'],[byid[k]['text'] for k in s[mode]])})
 proto={'research_role':'POST_HOC_STABILITY_CHECK_ALL_PRIMARY_ENHANCED_NOT_NEW_TEST_COHORT',
  'repeats':3,'instances_per_repeat':12,'unique_actual_payloads_per_repeat':len({digest(json.dumps(x['payload'],sort_keys=True)) for x in req}),
  'all_primary_QID_included':sorted({x['qid'] for x in req}),'max_HTTP_attempts':72,'token_unit_cap':400000,
  'fresh_call_policy':'Separate explicit replication cache namespace per repeat; exact duplicate BASE/V2 contexts reuse within a repeat. No historical cross-repeat responses reused.',
  'fixed_requests':req,'code_sha256':sha(__file__)}
 freeze(run/'repeat_protocol.json',proto)
 c=client(run,'reader_repeats',72,400000);base_namespace=c.namespace;protect_history()
 for trial in range(1,4):
  c.namespace=digest(base_namespace+'|explicit_fresh_replication|'+str(trial)+'|'+sha(run/'repeat_protocol.json'))
  for x in req:
   p=run/'repeated_reader'/str(trial)/f"{x['id']}__{x['mode']}.json"
   if p.exists():continue
   c.qid=x['qid'];c.condition=x['condition'];c.stage='reader_replication'
   put(run/'status.json',{'phase':'FRESH_READER_REPLICATION','trial':trial,'instance':x['id'],'mode':x['mode'],'at':now()})
   result=infer(c,x['payload'])
   put(p,{'trial':trial,**x,'result':result,'at':now()});put(run/'api_usage.json',c.summary())
   print(json.dumps({'trial':trial,'id':x['id'],'mode':x['mode'],'cache_hit':result['cache_hit']}),flush=True)
 put(run/'reader_repeats.completed.json',{'status':'COMPLETED','trials':3,'instances':36,'api':c.summary()})
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
