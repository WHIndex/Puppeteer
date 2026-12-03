"""Real MuSiQue/HippoRAG2 asset audit. No model is instantiated, no API calls."""
import argparse,collections,importlib.metadata,pickle,subprocess,sys
import pyarrow.parquet as pq
from common import *

def main(run):
 run.mkdir(parents=True,exist_ok=True)
 if (run/'pilot_protocol.json').exists():
  original=read(run/'input_integrity.json')
  results={p:sha(p)==value for p,value in original.items()}
  results.update({p:sha(ROOT/p)==value for p,value in read(run/'environment.json')['source_sha256'].items()})
  print(json.dumps({'mode':'verify_existing_read_only','matches':results,'passed':all(results.values())}))
  if not all(results.values()):raise RuntimeError('Frozen source integrity mismatch')
  return
 qs=read(ROOT/'reproduce/dataset/musique.json');corpus=read(ROOT/'reproduce/dataset/musique_corpus.json')
 texts=[d['title']+'\n'+d['text'] for d in corpus];byid={docid(s):s for s in texts}
 assert len(qs)==1000 and len({q['id'] for q in qs})==1000 and len(byid)==11656
 openie=read(ROOT/'outputs/musique/openie_results_ner_gpt-4o-mini.json')['docs']; oi={x['idx']:x for x in openie}
 audit={'at':now(),'api_calls':0,'original_documents':len(texts),'questions':len(qs),'valid_gold':sum(q['answer']!='TBD' for q in qs),
        'openie_rows':len(openie),'openie_exact_text_matches':sum(k in oi and oi[k]['passage']==s for k,s in byid.items()),'stores':{}}
 for kind,prefix in [('chunk','chunk-'),('entity','entity-'),('fact','fact-')]:
  p=HIST/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet'
  pf=pq.ParquetFile(p);df=pq.read_table(p,columns=['hash_id','content']).to_pydict()
  rows=dict(zip(df['hash_id'],df['content']))
  valid=sum(k==prefix+__import__('hashlib').md5(s.encode()).hexdigest() for k,s in rows.items())
  audit['stores'][kind]={'path':str(p),'rows':pf.metadata.num_rows,'bytes':p.stat().st_size,'sha256':sha(p),'unique_ids':len(rows),'content_id_matches':valid,'embedding_type':str(pf.schema_arrow.field('embedding').type)}
  if kind=='chunk':audit['passage_exact_text_matches']=sum(rows.get(k)==s for k,s in byid.items())
 graph_path=HIST/MODEL_DIR/'graph.pickle'
 with graph_path.open('rb') as f:g=pickle.load(f)
 audit['graph']={'path':str(graph_path),'sha256':sha(graph_path),'nodes':g.vcount(),'edges':g.ecount(),'directed':g.is_directed(),'passage_nodes':sum(n.startswith('chunk-') for n in g.vs['name']),'missing_passage_nodes':len(set(byid)-set(g.vs['name'])),'duplicate_edges':g.ecount()-len(set(g.get_edgelist()))}
 audit['local_graph_equals_historical']=sha(ROOT/'outputs/musique'/MODEL_DIR/'graph.pickle')==sha(graph_path)
 audit['compatible_contents']=audit['openie_exact_text_matches']==11656 and audit['passage_exact_text_matches']==11656 and audit['graph']['missing_passage_nodes']==0
 audit['reuse_cost']={'original_openie_calls_required':0 if audit['compatible_contents'] else None,'original_passage_encodings_required':0 if audit['compatible_contents'] else None,'copy_bytes_per_condition':sum(x['bytes'] for x in audit['stores'].values())+graph_path.stat().st_size,'incremental_graph_safety':'not_verified; add_new_edges appends all rebuilt fact edges without existing-edge exclusion','alternative':'native graph reconstruction on a private copy, reusing OpenIE and embeddings; no hand edits'}
 write(run/'index_reuse_audit.json',audit)
 env={'python':sys.executable,'root_git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'historical_repo_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=HIST.parents[1],text=True).strip(),'official_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=OFFICIAL,text=True).strip(),'versions':{x:importlib.metadata.version(x) for x in ('torch','transformers','igraph','openai')},'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/embedding_store.py',ROOT/'src/hipporag/embedding_model/NVEmbedV2.py',ROOT/'src/hipporag/utils/config_utils.py']}}
 write(run/'environment.json',env)
 jsonl(run/'question_only.jsonl',[{'qid':q['id'],'question':q['question']} for q in qs])
 evaluation=[]
 for q in qs:
  gold=[p['title']+'\n'+p['paragraph_text'] for p in q['paragraphs'] if p['is_supporting']]
  evaluation.append({'qid':q['id'],'answer':q['answer'],'aliases':q['answer_aliases'],'valid_gold':q['answer']!='TBD','gold_doc_ids':[docid(s) for s in gold],'hops':len(q['question_decomposition'])})
 jsonl(run/'evaluation_gold.jsonl',evaluation)
 write(run/'input_integrity.json',{str(p):sha(p) for p in [ROOT/'reproduce/dataset/musique.json',ROOT/'reproduce/dataset/musique_corpus.json',ROOT/'outputs/musique/openie_results_ner_gpt-4o-mini.json']})
 (run/'hipporag2_environment_audit.md').write_text('# HippoRAG2 环境审计\n\n目标接口为本项目 `src.hipporag.HippoRAG`，使用原生 index/retrieve/rag_qa。Git HEAD 不能代表工作树源码，实际源码 SHA256 记录于 environment.json。历史原项目只读。\n\n'+json.dumps(env,ensure_ascii=False,indent=2)+'\n')
 (run/'index_reuse_audit.md').write_text('# MuSiQue 资产复用审计\n\n'+json.dumps(audit,ensure_ascii=False,indent=2)+'\n\n这是内容与存储兼容性核验；原生加载、无新增文档 index 和增量边重复测试须单独记录，未执行前不得宣称已通过。\n')
 print(json.dumps({k:v for k,v in audit.items() if k!='stores'},ensure_ascii=False))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);a=p.parse_args();main(a.run.resolve())
