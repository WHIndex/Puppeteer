from __future__ import annotations
import re,unicodedata
from dataclasses import dataclass,asdict
from difflib import SequenceMatcher

TRANSLATE=str.maketrans({'Æ':'Ae','æ':'ae','Ø':'O','ø':'o','Ł':'L','ł':'l','Đ':'D','đ':'d','Þ':'Th','þ':'th','Ð':'D','ð':'d','Œ':'Oe','œ':'oe'})
GENERIC={'prince','princess','king','queen','lord','lady','count','countess','duke','duchess','baron','baroness','sir','film','song','the','of'}

def norm(x:str)->str:
 x=unicodedata.normalize('NFKD',str(x).translate(TRANSLATE)).encode('ascii','ignore').decode().lower()
 return ' '.join(re.findall(r'[a-z0-9]+',x))

def core_tokens(x:str)->set[str]: return {t for t in norm(x).split() if t not in GENERIC}

def score(a:str,b:str)->float:
 na,nb=norm(a),norm(b);aa,bb=core_tokens(a),core_tokens(b)
 containment=(len(aa&bb)/max(1,min(len(aa),len(bb))))
 return max(SequenceMatcher(None,na,nb).ratio(),containment)

@dataclass
class Resolution:
 mention:str; canonical:str; score:float; decision:str; evidence_title:str; source_doc_id:str; conflicts:str
 def json(self):return asdict(self)

def resolve(mention:str,docs:list[str],doc_ids:list[str],enabled:bool=True)->Resolution:
 if not enabled:return Resolution(mention,mention,1.0,'IDENTITY_DISABLED','','','')
 ranked=[]
 for i,doc in enumerate(docs):
  title=doc.split('\n',1)[0].strip();s=score(mention,title)
  substring=norm(mention) and (norm(mention) in norm(title) or norm(title) in norm(mention))
  ma=[x for x in norm(mention).split() if x not in GENERIC];ta=[x for x in norm(title).split() if x not in GENERIC]
  # A shared dynasty/place token is insufficient to merge two people with
  # different leading given names.
  if not substring and len(ma)>=2 and len(ta)>=2 and ma[0]!=ta[0] and SequenceMatcher(None,ma[0],ta[0]).ratio()<.70:s=min(s,.65)
  if substring:s=max(s,.96)
  ranked.append((s,-i,title,doc_ids[i] if i<len(doc_ids) else ''))
 ranked.sort(reverse=True);best=ranked[0] if ranked else (0,0,mention,'')
 conflicts='|'.join(x[2] for x in ranked[1:4] if x[0]>=best[0]-.03 and x[0]>=.72)
 if best[0]>=.72 and not conflicts:return Resolution(mention,best[2],best[0],'MERGED_UNIQUE_TITLE',best[2],best[3],'')
 if best[0]>=.88:return Resolution(mention,best[2],best[0],'MERGED_WITH_CONFLICT',best[2],best[3],conflicts)
 return Resolution(mention,mention,best[0],'KEPT_LITERAL_UNCERTAIN',best[2],best[3],conflicts)

