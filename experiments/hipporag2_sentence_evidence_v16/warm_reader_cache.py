"""Import only exact successful historical Reader payloads; no network."""
from common import *
from runner import reader_payload
import sqlite3
def main():
 r=current();ds={(x['id'],x['route']):x for x in lines(r/'development_decisions.jsonl')};items=lines(r/'development_inputs.jsonl')
 existing=next((r/'requests').glob('*.json'));endpoint=read(existing)['endpoint_sha256'];wanted={}
 for item in items:
  for route in item['plans']:
   ids=ds[item['id'],route]['decision']['selected_ids'];lookup={d['doc_id']:d for d in item['masked_pool']};p=reader_payload(item['question'],[lookup[k]['text'] for k in ids]);key=digest(endpoint+'|'+canonical(p));wanted[key]=p
 paths=sorted((V13/'native_records').glob('*/*/*_reader.json'))
 paths+=sorted((ROOT/'runs/20261118_183922_hipporag2_native_controls_v12_6/native_records').glob('*/*/*_reader.json'))
 candidates={}
 for path in paths:
  old=read(path);key=old.get('request_sha256')
  if key not in wanted:continue
  request=old['request'];p=request['payload'];raw=request['raw_response'];rs=canonical(raw)
  if p!=wanted[key] or key!=digest(endpoint+'|'+canonical(p)) or digest(rs)!=old['response_sha256']:continue
  if raw['choices'][0]['finish_reason']=='length':continue
  candidates.setdefault(key,(path,p,rs,old['response_sha256']))
 imported=[]
 with sqlite3.connect(r/'api.sqlite') as db:
  for key,(path,p,rs,rh) in candidates.items():
   if db.execute('select 1 from requests where key=?',(key,)).fetchone():continue
   db.execute('insert into requests values(?,?,?,?,?,?)',(key,'reader',canonical(p),'DONE',rs,rh));receipt={'key':key,'source':str(path),'source_sha256':sha(path),'response_sha256':rh,'API_calls':0}
   put(r/'cache_imports'/(key+'.json'),receipt);imported.append(receipt)
 put(r/'reader_cache_warmup.json',{'historical_files_checked':len(paths),'wanted_unique_payloads':len(wanted),'exact_cached_payloads_imported':len(imported),'receipts':imported,'API':0});print('Imported exact successful Reader payloads:',len(imported))
if __name__=='__main__':main()
