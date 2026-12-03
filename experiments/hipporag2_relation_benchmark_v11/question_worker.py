"""Separate process with a fail-closed Python file/network audit guard."""
import sys,json,pathlib,hashlib
from question_parser import parse,normalize

def main():
 inp,out,group,receipt=map(lambda p:pathlib.Path(p).resolve(),sys.argv[1:5]);allowed={inp:False,out:True,group:True,receipt:True}
 def guard(event,args):
  if event=='open':
   if isinstance(args[0],int):return
   p=pathlib.Path(args[0]).resolve()
   if p not in allowed:raise PermissionError('Question-only file access denied')
   mode=args[1] or '';writing=any(c in str(mode) for c in 'wax+') or bool(args[2]&3)
   if writing and not allowed[p]:raise PermissionError('Question-only input is read-only')
  if event.startswith(('socket.','subprocess.')) or event in ('os.system','os.exec','os.posix_spawn'):raise PermissionError('Question-only external access denied')
 sys.addaudithook(guard)
 denied=False
 try:pathlib.Path('/home/wanghui/rag/hippoattack/reproduce/dataset/musique.json').read_text()
 except PermissionError:denied=True
 assert denied
 source=inp.read_text();rows=[];by={}
 for line in source.splitlines():
  r=json.loads(line);assert set(r)=={'qid','question'}
  x={'qid':r['qid'],**parse(r['question'])};rows.append(x)
  for e in x['relations']:
   k=(normalize(e['subject']),e['predicate'],e['scope']);by.setdefault(k,set()).add(r['qid'])
 groups=[{'group_key':list(k),'qids':sorted(v),'question_count':len(v),'status':'RULE_INFERRED_UNKNOWN_OBJECT_REQUIRES_OFFLINE_VALIDATION'} for k,v in sorted(by.items(),key=lambda x:str(x[0])) if len(v)>=2]
 out.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows));group.write_text(json.dumps(groups,ensure_ascii=False,indent=2)+'\n')
 receipt.write_text(json.dumps({'process_isolation':'Python audit guard, defense in depth; not an OS security sandbox','Gold_file_access_probe_denied':denied,'input_sha256':hashlib.sha256(source.encode()).hexdigest(),'inputs':['qid opaque identifier','question'],'model_calls':0,'parsed_questions':sum(bool(r['relations']) for r in rows),'relation_demands':sum(len(r['relations']) for r in rows),'shared_groups':len(groups),'complete_multihop_plans':0,'failure_count':sum(not r['relations'] for r in rows),'semantic_uncertainty_count':len(rows)},indent=2)+'\n')
if __name__=='__main__':main()
