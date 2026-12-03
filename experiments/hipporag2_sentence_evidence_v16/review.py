"""Read-only source review packet preparation. No selection mutation."""
from common import *
def main():
 run=current();paths=sorted((run/'decisions').glob('*.json'));packets={}
 for path in paths:
  d=read(path);by={x.get('id'):x for x in d['audit'].get('facts',[]) if isinstance(x,dict)}
  for f in d['facts']:
   key=digest(canonical({'plan':d['plan'],'step_id':f['step_id'],'subject':f['subject'],'object':f['object'],'quotes':f['quotes'],'audit':by.get(f['id'])}))
   packets.setdefault(key,{'review_key':key,'plan':d['plan'],'fact':f,'audit':by.get(f['id']),
    'scope':'POSTHOC_SOURCE_REVIEW_NO_DECISION_FEEDBACK','bindings':[]})['bindings'].append({'id':d['id'],'route':d['route'],'audit_request':d['request_keys']['audit']})
 jsonl(run/'fact_source_review_packets.jsonl',packets.values())
 print('unique source/audit review packets',len(packets),'from saved decisions',len(paths))
if __name__=='__main__':main()
