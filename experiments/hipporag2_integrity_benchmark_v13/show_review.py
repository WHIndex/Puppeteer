import sys
from common import *
if __name__=='__main__':
 r=current();packets=lines(r/'audit_packets.jsonl');src={s['doc_id']:s for s in lines(r/'audit_source_texts.jsonl')};seen=set()
 for i in map(int,sys.argv[1:]):
  x=packets[i-1];print('\nGROUP',i,x['group']['relation_id'])
  for q in x['questions']:
   print('Q',q['qid'],q['question'],'GOLD',q['gold'])
   for st in q['steps']:
    k=st['source_id'];print('STEP',st['question'],'=>',st['answer'],k)
    if k not in seen and k not in x['group']['source_doc_ids']:print(src[k]['text']);seen.add(k)
