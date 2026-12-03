"""Frozen Gold-blind evidence methods. No file, QID, condition, label or Gold access."""
from __future__ import annotations
import re
from functools import lru_cache

STOP=set("the a an of and or in on at to from with by for is was were are who what which where when how does did do that this it its as be been would could whose name called".split())
STRICT={"father","mother","place of birth","date of birth","place of death","date of death"}
RELATIONS={
 "spouse":("spouse","husband","wife","married"),"child":("child","son","daughter","children"),
 "father":("father",),"mother":("mother",),"sibling":("sibling","brother","sister"),
 "place of birth":("born","birthplace","place birth"),"educated at":("educated","attended","school","university"),
 "employer":("employer","worked","work for"),"founded by":("founded","founder"),
 "creator":("created","creator"),"country":("country",),"award received":("award",),
 "performer":("performer","performed","actor","singer"),"director":("director","directed"),
 "distributed by":("distributed","distributor"),"has part":("part","includes"),
}
UNCERTAIN=("according to","citation needed","allegedly","reportedly","might","possibly")

def norm(x):return " ".join(re.findall(r"[a-z0-9]+",(x or "").lower()))
@lru_cache(maxsize=16384)
def words(x):return frozenset(w for w in re.findall(r"[a-z0-9]+",(x or "").lower()) if len(w)>2 and w not in STOP)
def relations(question):
 q=norm(question);found=[]
 for name,aliases in RELATIONS.items():
  if any(a in q for a in aliases):found.append(name)
 return tuple(found)
def pred_relation(predicate):
 p=norm(predicate)
 return {name for name,aliases in RELATIONS.items() if any(a in p for a in aliases)}
def entities(c):
 out=set()
 for t in c.get("triples",[]):
  if len(t)==3:out|={norm(t[0]),norm(t[2])}
 return {x for x in out if x}
def supported_relations(c):
 out=set()
 for t in c.get("triples",[]):
  if len(t)==3:out|=pred_relation(t[1])
 return out
@lru_cache(maxsize=8192)
def shingles(x,n=5):
 w=norm(x).split();return {tuple(w[i:i+n]) for i in range(max(0,len(w)-n+1))}
def duplicate(a,b):
 if a["doc_id"]==b["doc_id"]:return True
 x,y=shingles(a["text"]),shingles(b["text"])
 return bool(x or y) and len(x&y)/len(x|y)>=.82
def dedup(candidates,selected):return [c for c in candidates if not any(duplicate(c,s) for s in selected)]
def relation_score(question,c,selected):
 req=set(relations(question));sup=supported_relations(c);qwords=words(question)
 link=bool(entities(c)&set().union(*(entities(x) for x in selected))) if selected else False
 anchor=len(words(c["text"])&qwords)
 return 8*len(req&sup)+3*int(link)+.25*anchor-.01*c["rank"]
def safe_extras(question,pool,base,n):
 req=set(relations(question));existing=set().union(*(supported_relations(x) for x in base))
 ranked=[]
 for c in dedup(pool[5:],base):
  sup=supported_relations(c);missing=bool((req-existing)&sup)
  linked=bool(entities(c)&set().union(*(entities(x) for x in base)))
  # Require actual extracted relation support and an identity bridge; keywords alone never qualify.
  if not sup or not (missing or linked):continue
  ranked.append((relation_score(question,c,base)+5*int(missing),-c["rank"],c))
 ranked.sort(key=lambda x:(x[0],x[1]),reverse=True)
 return [x[2] for x in ranked[:n]]
def conflicts(pool):
 claims={}
 for c in pool:
  for t in c.get("triples",[]):
   if len(t)!=3:continue
   s,p,o=map(norm,t);rels=pred_relation(p)
   for rel in rels&STRICT:claims.setdefault((s,rel),[]).append((o,c["doc_id"]))
 out=[]
 for (s,p),values in claims.items():
  objects={x[0] for x in values}
  if len(objects)>1:out.append({"subject":s,"predicate":p,"objects":sorted(objects),"documents":sorted({x[1] for x in values})})
 return out
def answer_supported(answer,pool):
 a=norm(answer)
 return bool(a) and any(a in norm(c["text"]) for c in pool)
def structure(pool):
 return [{"doc_id":c["doc_id"],"rank":c["rank"],"triples":c.get("triples",[])[:12]} for c in pool]

METHODS=("BASE","ABC","V17","TOP8","TOP10","D1_SIMPLE","D1_STRUCTURED",
 "D2_ADD1","D2_ADD2","D2_ADD3","D2_REPLACE5","D3_RELATION","D3_CONSERVATIVE",
 "D4_FUSION","D5A_CONFLICT","D5B_SOURCE_VERIFY","D6_CITATION","D6_CHAIN","D6_CHAIN_CONFLICT",
 "D7_SELECTIVE","SIMPLE_CONFLICT_ABSTAIN","ALWAYS_ABSTAIN")

def apply(question,primary,secondary,native_answer,method,abc_ids=None,v17_ids=None):
 if method not in METHODS:raise ValueError(method)
 base=primary[:5];meta={"triggered":False,"reason":"KEEP_BASE","prompt_variant":"NATIVE","abstain":False}
 if method=="BASE":return base,meta
 if method=="ABC" and abc_ids:
  by={x["doc_id"]:x for x in primary};return [by[x] for x in abc_ids if x in by],{**meta,"triggered":abc_ids!=[x["doc_id"] for x in base],"reason":"LEGACY_ABC"}
 if method=="V17" and v17_ids:
  by={x["doc_id"]:x for x in primary};return [by[x] for x in v17_ids if x in by],{**meta,"triggered":v17_ids!=[x["doc_id"] for x in base],"reason":"LEGACY_V17"}
 if method=="TOP8":return primary[:8],{**meta,"triggered":True,"reason":"NATIVE_TOP8"}
 if method=="TOP10":return primary[:10],{**meta,"triggered":True,"reason":"NATIVE_TOP10"}
 if method=="D1_SIMPLE":return base,{**meta,"triggered":True,"prompt_variant":"SIMPLE_RELATION_INSTRUCTION","reason":"PROMPT_ONLY"}
 if method=="D1_STRUCTURED":return base,{**meta,"triggered":True,"prompt_variant":"STRUCTURED_EVIDENCE","reason":"PROMPT_ONLY"}
 if method.startswith("D2_ADD"):
  n=int(method[-1]);extra=safe_extras(question,primary,base,n)
  return base+extra,{**meta,"triggered":bool(extra),"reason":"SAFE_RELATION_AUGMENT","added":len(extra)}
 if method=="D2_REPLACE5":
  extra=safe_extras(question,primary,base,1)
  # Conservative replacement only if the last native document has no recognized relation.
  if extra and not supported_relations(base[-1]):return base[:-1]+extra,{**meta,"triggered":True,"reason":"HIGH_CONFIDENCE_RELATION_REPLACE"}
  return base,meta
 if method in ("D3_RELATION","D3_CONSERVATIVE"):
  req=set(relations(question));scored=sorted(primary,key=lambda c:(relation_score(question,c,[]),-c["rank"]),reverse=True)
  candidate=sorted(scored[:5],key=lambda c:c["rank"])
  covered=set().union(*(supported_relations(x) for x in candidate))
  if method=="D3_CONSERVATIVE" and (not req or not req<=covered):return base,meta
  return candidate,{**meta,"triggered":[x["doc_id"] for x in candidate]!=[x["doc_id"] for x in base],"reason":"RELATION_CONSTRAINED"}
 if method=="D4_FUSION":
  union=base[:];seen={x["doc_id"] for x in primary}
  candidates=[x for x in secondary if x["doc_id"] not in seen]
  extra=safe_extras(question,base+candidates,base,3)
  return base+extra,{**meta,"triggered":bool(extra),"reason":"GRAPH_DENSE_COMPLEMENT","added":len(extra)}
 conf=conflicts(base)
 if method in ("D5A_CONFLICT","D5B_SOURCE_VERIFY"):
  variant="CONFLICT_PRESENTATION" if method=="D5A_CONFLICT" else "SOURCE_RELATION_VERIFY"
  return base,{**meta,"triggered":bool(conf),"prompt_variant":variant,"reason":"STRICT_RELATION_CONFLICT" if conf else "NO_CONFLICT","conflicts":conf}
 unsupported=not answer_supported(native_answer,base)
 if method in ("D6_CITATION","D6_CHAIN","D6_CHAIN_CONFLICT"):
  variant={"D6_CITATION":"ANSWER_CITATION_VERIFY","D6_CHAIN":"ANSWER_CHAIN_VERIFY","D6_CHAIN_CONFLICT":"ANSWER_CHAIN_CONFLICT_VERIFY"}[method]
  return base,{**meta,"triggered":unsupported or (method.endswith("CONFLICT") and bool(conf)),"prompt_variant":variant,"reason":"ANSWER_UNSUPPORTED_OR_CONFLICT","conflicts":conf}
 if method=="SIMPLE_CONFLICT_ABSTAIN":return base,{**meta,"triggered":bool(conf),"reason":"STRICT_CONFLICT_ABSTAIN","abstain":bool(conf)}
 if method=="ALWAYS_ABSTAIN":return base,{**meta,"triggered":True,"reason":"NEGATIVE_CONTROL","abstain":True}
 if method=="D7_SELECTIVE":
  extra=safe_extras(question,primary,base,2)
  if not extra:
   unseen=[x for x in secondary if x["doc_id"] not in {z["doc_id"] for z in primary}]
   extra=safe_extras(question,base+unseen,base,2)
  ctx=base+extra
  conf=conflicts(ctx);unsupported=not answer_supported(native_answer,ctx)
  variant="SELECTIVE_INTEGRITY" if conf or unsupported else "NATIVE"
  return ctx,{**meta,"triggered":bool(extra) or bool(conf) or unsupported,"prompt_variant":variant,
              "reason":"SELECTIVE_AUGMENT_VERIFY","added":len(extra),"conflicts":conf}
 raise AssertionError(method)
