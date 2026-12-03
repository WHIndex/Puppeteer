"""Bounded transport diagnostics; synthetic unit fixture, never efficacy evidence."""
from common import *
from api import API
from prompts import GROUND,payload
from tests import fixture
def main():
 r=current();q,p,docs,*_=fixture();api=API();out=[]
 data={'question':q,'contract':p,'documents':[{'doc_id':d['doc_id'],'text':d['text']} for d in docs]}
 variants=[]
 pp=payload(GROUND,data,'grounding');pp['messages'][0]['content']+='\nReturn valid JSON.'
 variants.append(('synthetic_same_8192_add_JSON_DIAGNOSTIC_ONLY',pp))
 failed=next(p for p in (r/'failed_requests').glob('*.json') if read(p)['stage']=='grounding');pp=read(failed)['payload'];pp['messages'][0]['content']+='\nReturn valid JSON.'
 variants.append(('real_same_8192_add_JSON_DIAGNOSTIC_ONLY',pp))
 put(r/'transport_probe_json_format_plan.json',{'at':now(),'requests':[{'name':n,'payload_sha256':digest(canonical(p))} for n,p in variants],'maximum_attempts':6,'in_efficacy_metrics':False,'only_change':'Append Return valid JSON to system message, identical input and output cap.'})
 for name,p in variants:
  x=api.ask('transport_probe',p);out.append({'name':name,'key':x['key'],'status':'SUCCESS' if x['raw_response'] else 'EXHAUSTED','parse_error':x.get('parse_error')})
 put(r/'transport_probe_json_format_results.json',out);print(out)
if __name__=='__main__':main()
