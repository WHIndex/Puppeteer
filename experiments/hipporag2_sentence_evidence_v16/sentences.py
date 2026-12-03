"""Immutable sentence references and bounded same-document context expansion."""
import re,hashlib
def catalog(pool):
 rows=[]
 for di,d in enumerate(pool):
  spans=[]
  for line in re.finditer(r'[^\n]+',d['text']):
   cursor=line.start()
   for part in re.split(r'(?<=[.!?])\s+(?=[A-Z"“])',line.group()):
    start=d['text'].find(part,cursor);end=start+len(part);cursor=end
    spans.append({'start':start,'end':end,'text':part})
  for si,s in enumerate(spans):
   rows.append({'sid':f'D{di:02d}S{si:03d}','doc_id':d['doc_id'],'sentence_index':si,'is_title':si==0,
    'source_sha256':hashlib.sha256(d['text'].encode()).hexdigest(),**s})
 return rows
def expand(refs,rows,context=True):
 lookup={s['sid']:s for s in rows}
 if not isinstance(refs,list) or not refs or len(refs)>6 or not all(isinstance(x,str) and x in lookup for x in refs):raise ValueError('INVALID_SENTENCE_REFERENCE')
 docs={lookup[s]['doc_id'] for s in refs}
 if len(docs)!=1:raise ValueError('CROSS_DOCUMENT_FACT')
 if all(lookup[s]['is_title'] for s in refs):raise ValueError('TITLE_ONLY_ASSERTION')
 original=set(refs);wanted=set(refs)
 if context:
  indexes={lookup[s]['sentence_index'] for s in refs}
  for s in rows:
   if s['doc_id'] in docs and (s['is_title'] or any(i-2<=s['sentence_index']<=i+1 for i in indexes)):wanted.add(s['sid'])
 selected=[s for s in rows if s['sid'] in wanted]
 return {'doc_id':next(iter(docs)),'spans':selected,'anchor_ids':sorted(original),'context_added_ids':sorted(wanted-original)}
def model_catalog(rows):
 return [{'sid':s['sid'],'text':s['text']} for s in rows]
