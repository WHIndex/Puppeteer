"""Read-only attribution and response-shape diagnostics, not selector retuning."""
import ast,collections,re,argparse
from io_utils import *
from evaluate import contexts
def main(run):
 ns={'re':re}
 source=ROOT/'src/hipporag/utils/misc_utils.py'
 node=next(n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='text_processing')
 exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),ns)
 proc=ns['text_processing'];prov=collections.defaultdict(list)
 for d in read(B/'conditions/clean/index/openie_results_ner_gpt-4o-mini.json')['docs']:
  for t in d['extracted_triples']:
   if len(t)==3:prov[tuple(proc(t))].append(d['idx'])
 checks=[]
 for p in (run/'guard_native').glob('*.json'):
  z=read(p);tr=z['Graph']['trace'];accepted={tuple(f) for f in tr['accepted_facts']}
  for f in tr['candidate_facts']:
   fact=tuple(ast.literal_eval(f['text']));checks.append({'qid':z['qid'],'fact':fact,'accepted':fact in accepted,
     'native_normalized_OpenIE_source_ids':sorted(set(prov.get(tuple(proc(list(fact))),[]))),
     'status':'TRACED_CURRENT_OPENIE' if tuple(proc(list(fact))) in prov else 'NOT_FOUND_CURRENT_OPENIE'})
 csvout(run/'guard_selected_fact_provenance.csv',checks)
 diagnostics=[]
 for x in contexts(run):
  p=run/'selection'/f"{x['id']}.json"
  if not p.exists():continue
  z=read(p);raw=z['API']['raw_response'];row={'id':x['id'],'decision':z['V3_trace']['status'],'complete_claim':None,
     'diagnosis':'','quote_failures':[],'uncertainty':''}
  try:
   r=json.loads(raw);row['complete_claim']=r.get('complete_chain');row['uncertainty']=r.get('uncertainty','')
   if r.get('complete_chain') is False and not r.get('supporting_docs'):row['diagnosis']='EXPLICIT_INCOMPLETE_EMPTY_SUPPORT_BASELINE_FALLBACK'
   else:
    for f in r.get('chain',[]):
     i=f.get('doc');q=f.get('quote','')
     if type(i) is not int or not 1<=i<=20 or q not in x['pool'][i-1]['text']:
      row['quote_failures'].append({'doc':i,'claimed_quote':q})
    row['diagnosis']='NONVERBATIM_OR_MISATTRIBUTED_QUOTE' if row['quote_failures'] else z['V3_trace']['status']
  except (ValueError,TypeError,AttributeError):row['diagnosis']='MALFORMED_JSON_OR_SCHEMA'
  diagnostics.append(row)
 jsonl(run/'selector_response_diagnostics.jsonl',diagnostics)
 put(run/'post_audit.json',{'fact_candidate_occurrences':len(checks),'accepted_fact_occurrences':sum(r['accepted'] for r in checks),
  'untraced_candidate_occurrences':sum(r['status'].startswith('NOT_FOUND') for r in checks),
  'untraced_accepted_occurrences':sum(r['accepted'] and r['status'].startswith('NOT_FOUND') for r in checks),
  'selector_diagnostics':dict(collections.Counter(r['diagnosis'] for r in diagnostics)),
  'status_label_note':'V3 implementation labels empty incomplete chains INVALID before testing complete_chain. Both paths return identical original Top-5; diagnostic classification here does not change selection.',
  'saved_new_query_vectors':len(list((run/'query_embeddings').glob('*.npy'))),
  'query_vector_limit':'First query encoded in initial attempt but its arrays were not persisted before engineering failure; full fact/PPR ranks and response survived. Other 3 queries have both triple/passage arrays.'})
 print(json.dumps(read(run/'post_audit.json'),ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
