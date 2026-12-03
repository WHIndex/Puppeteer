"""Conservative typed bindings. SUPPORTED means supported by quoted text, not verified truth."""
import re,unicodedata
def norm(s):
 s=unicodedata.normalize('NFKD',str(s)).replace('&',' and ')
 return ' '.join(re.sub(r'[^\w]+',' ',s.lower()).split())
def entity_key(s,kind='entity'):
 s=norm(s)
 if kind=='device' and s.endswith('s'):s=s[:-1]
 if kind=='work':s=re.sub(r'\bfilm\b','',s);s=' '.join(s.split())
 return s
def work_match(a,b):
 a,b=entity_key(a,'work'),entity_key(b,'work')
 if a==b:return 'SUPPORTED'
 # A missing year can be under-specified; a sequel suffix is never dropped.
 years=lambda s:set(re.findall(r'\b(?:18|19|20)\d{2}\b',s))
 strip=lambda s:' '.join(re.sub(r'\b(?:18|19|20)\d{2}\b','',s).split())
 if strip(a)!=strip(b):return 'CONTRADICTED'
 if years(a) and years(b) and years(a)!=years(b):return 'CONTRADICTED'
 return 'AMBIGUOUS'
def version_contains(have,want):
 if have==want:return True
 if have.endswith('.x'):return want.startswith(have[:-1])
 return False
def numeric_equivalence(a,b,source_equivalences):
 def val(s):
  m=re.fullmatch(r'\s*([\d.]+)\s*(mA|A|mV|V|W)\s*',s)
  if not m:return None
  factor,kind={'mA':(.001,'current'),'A':(1,'current'),'mV':(.001,'voltage'),'V':(1,'voltage'),'W':(1,'power')}[m[2]]
  return float(m[1])*factor,kind
 x,y=val(a),val(b)
 if x and y:return 'SUPPORTED' if x[1]==y[1] and abs(x[0]-y[0])<1e-9 else 'CONTRADICTED'
 return 'SUPPORTED' if (a,b) in source_equivalences or (b,a) in source_equivalences else 'UNKNOWN'
def local_alias(short,full_names):
 k=norm(short);names=sorted({n for n in full_names if norm(n)==k or norm(n).endswith(' '+k)})
 return (names[0],'SUPPORTED') if len(names)==1 else (None,'AMBIGUOUS' if names else 'UNKNOWN')
def match(edge,fact,bindings,version=3,relaxed=False,work_families=None):
 if fact['predicate']!=edge['predicate'] or fact['status']!='SUPPORTED':return 'UNKNOWN',None
 if relaxed:return 'SUPPORTED',{**bindings,edge['object']:fact['object']}
 if fact['subject_type']!=edge['subject_type'] or fact['object_type']!=edge['object_type']:return 'CONTRADICTED',None
 subject=bindings.get(edge['subject']) if edge['subject'].startswith('?') else edge['subject']
 if subject is None:return 'UNKNOWN',None
 if edge['subject_type']=='work':
  status=work_match(subject,fact['subject'])
  if status=='CONTRADICTED':return status,None
  if status=='AMBIGUOUS' and version<2:return status,None
 else:
  if entity_key(subject,edge['subject_type'])!=entity_key(fact['subject'],edge['subject_type']):return 'CONTRADICTED',None
 req=edge['scope'];actual=fact['scope']
 if 'work' in req:
  w=work_match(req['work'],actual.get('work',''))
  if w=='CONTRADICTED':return w,None
  if w=='AMBIGUOUS':
   if version<2:return w,None
   family=' '.join(re.sub(r'\b(?:18|19|20)\d{2}\b','',entity_key(req['work'],'work')).split())
   if len((work_families or {}).get(family,set()))>1:return 'AMBIGUOUS',None
 for key in ('replaces','vendor','destination'):
  if key in req and norm(req[key])!=norm(actual.get(key,'')):return 'UNKNOWN',None
 if req.get('versions'):
  if not actual.get('versions'):return 'UNKNOWN',None
  if not all(any(version_contains(h,v) for h in actual['versions']) for v in req['versions']):return 'CONTRADICTED',None
 if req.get('function') and actual.get('function')!=req['function']:return 'UNKNOWN',None
 if req.get('gender')=='unspecified' and actual.get('gender') not in (None,'unspecified'):return 'AMBIGUOUS',None
 if req.get('phase')=='later' and actual.get('phase') not in ('later','eventually'):return 'UNKNOWN',None
 return 'SUPPORTED',{**bindings,edge['object']:fact['object']}
