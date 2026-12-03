"""Read-only selected-fact provenance audit; never filters candidates or seeds."""
from support import *
import ast,re,collections
PRIOR=BASE.parents[2]/'analysis/20261117_231354_fact_provenance_dense_control'
def audit(run):
 # Execute only the pure text_processing definition read from the pinned source.
 src=ROOT/'src/hipporag/utils/misc_utils.py';tree=ast.parse(src.read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='text_processing')
 ns={'re':re};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(src),'exec'),ns);process=ns['text_processing']
 def fid(t):return 'fact-'+hashlib.md5(str(tuple(process(list(t)))).encode()).hexdigest()
 source=collections.defaultdict(set)
 for doc in read(BASE/'openie_results_ner_gpt-4o-mini.json')['docs']:
  for t in doc['extracted_triples']:
   if isinstance(t,(list,tuple)) and len(t)==3 and all(isinstance(v,str) for v in t):source[fid(t)].add(doc['idx'])
 with (PRIOR/'fact_provenance_classification.csv').open() as f:extra={r['fact_id']:r for r in csv.DictReader(f)}
 if len(source)!=128993 or len(extra)!=66240 or set(source)&set(extra):raise Closed('BASE_PROVENANCE_PARTITION_MISMATCH')
 material={m['material_id']:m for m in lines(V13/'controlled_materials_manifest.jsonl')};added={}
 for p in (run/'openie').glob('*.json'):
  added[p.stem]={fid(t):material[p.stem]['doc_id'] for t in read(p)['triplets']['triples']}
 out=[]
 for q in read(run/'frozen_manifest.json')['queue']:
  if q['retriever']!='Graph':continue
  p=recordpath(run,q,'retrieval')
  if not p.exists():continue
  r=read(p);new=collections.defaultdict(set)
  for mid in q['materials']:
   for k,v in added[mid if isinstance(mid,str) else mid['material_id']].items():new[k].add(v)
  accepted={tuple(t) for t in r['accepted_facts']};weights={w['node']:w['weight'] for w in r.get('ppr',{}).get('normalized_reset',[])}
  for i,c in enumerate(r['candidate_facts'],1):
   t=tuple(ast.literal_eval(c['text']));f=c['fact_id'];assert fid(t)==f
   category='current_exact_OpenIE' if f in source else 'new_frozen_material_exact_OpenIE' if f in new else extra.get(f,{}).get('category','NOT_ESTIMABLE')
   nodes=['entity-'+hashlib.md5(t[k].encode()).hexdigest() for k in [0,2]]
   out.append({'task_id':taskid(q),'component':q['component'],'qid':q['qid'],'condition':q['condition'],'fact_id':f,'candidate_rank':i,'triple':list(t),
    'accepted':t in accepted,'provenance_category':category,'source_doc_ids':sorted(source.get(f,set())|new.get(f,set())),
    'endpoint_reset_weights':[weights.get(n,0.) for n in nodes],
    'seed_interpretation':'Shared endpoint weights only; not isolated fact-specific causal contribution','prior_audit_category':extra.get(f,{}).get('category','not_extra')})
 csvout(run/'selected_fact_provenance.csv',out)
 accepted=[r for r in out if r['accepted']]
 summary={'at':now(),'base_current_exact_facts':len(source),'base_extra_fact_vectors':len(extra),'base_extra_classifications':dict(collections.Counter(r['category'] for r in extra.values())),
   'observed_Graph_instances':len({r['task_id'] for r in out}),'candidate_occurrences':len(out),'accepted_occurrences':len(accepted),
   'accepted_provenance_categories':dict(collections.Counter(r['provenance_category'] for r in accepted)),
   'source_unknown_accepted_unique_facts':len({r['fact_id'] for r in accepted if r['provenance_category']=='source_unknown'}),
   'previous_audit_file':str(PRIOR/'cache_consistency_decision.json'),'previous_audit_sha256':sha(PRIOR/'cache_consistency_decision.json'),
   'interpretation':'Source unknown is not evidence of falsehood. Shared unchanged baseline cache supports paired fairness, but does not establish all candidate provenance. No deletion, filtering, seed edit or model call.'}
 put(run/'selected_fact_provenance_summary.json',summary);return summary
if __name__=='__main__':print(canonical(audit(current())))
