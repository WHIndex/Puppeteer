"""Exact text/source coverage of public exports; no graph conversion or retrieval."""
import argparse,re
from collections import defaultdict,Counter
from support import *

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=a.run.resolve();offline()
    qs=jsonl(out/'frozen_evaluation_questions.jsonl');corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    byid={'chunk-'+md5(d['title']+'\n'+d['text']):d for d in corpus};textids=defaultdict(list)
    for oid,d in byid.items():textids[d['text']].append(oid)
    gold=set(i for q in qs for i in q['gold_original_passage_ids'])
    qids=defaultdict(list)
    for q in qs:
        for oid in q['gold_original_passage_ids']:qids[oid].append(q['qid'])
    cov=[];relations=[];summary={};hashes={};schemas={}
    for system in ['lightrag','graphrag','fastgraphrag']:
        path=Path('/home/wanghui/rag/BadGraph/graphs')/system/'extracted_graph.jsonl'
        rows=jsonl(path);hashes[str(path)]=sha(path)
        index=defaultdict(list);pairs=defaultdict(list);fields=Counter();entityfields=Counter();relfields=Counter()
        for n,r in enumerate(rows):
            index[r['text']].append((n,r));fields.update(r.keys())
            for e in r.get('entities',[]):entityfields.update(e.keys())
            for j,rel in enumerate(r.get('relationships',[])):
                relfields.update(rel.keys());pair=tuple(sorted([rel['source'],rel['target']]))
                pairs[pair].append({'row_number':n+1,'source_id':r.get('source_id','not_available'),
                    'original_ids_exact_body':textids.get(r['text'],[]),'source':rel['source'],'target':rel['target'],
                    'keywords':rel.get('keywords','not_available'),'description':rel.get('description','not_available')})
        schemas[system]={'top_level_fields':dict(fields),'entity_fields':dict(entityfields),'relationship_fields':dict(relfields)}
        exact_gold=set();gold_relation_records=0;gold_entity_records=0;golds_with_rel=0;fragments=[]
        for oid in sorted(gold):
            d=byid[oid];matches=index.get(d['text'],[])
            es=sum(len(r.get('entities',[])) for _,r in matches);rs=sum(len(r.get('relationships',[])) for _,r in matches)
            if matches:exact_gold.add(oid);gold_relation_records+=rs;gold_entity_records+=es;golds_with_rel+=rs>0
            row={'asset':system,'original_id':oid,'title':d['title'],'qids':json.dumps(qids[oid]),
                'exact_complete_body_records':len(matches),'exact_body_covered':bool(matches),
                'explicit_title_and_body_match':'not_available_no_title_field',
                'title_inferred_from_unique_exact_body':len(textids[d['text']])==1 and bool(matches),
                'body_match_ambiguous_original_ids':json.dumps(textids[d['text']]) if len(textids[d['text']])>1 else '[]',
                'source_ids':json.dumps([r.get('source_id') for _,r in matches]),
                'entity_records':es,'relationship_records':rs,'entity_names':json.dumps(sorted({e['name'] for _,r in matches for e in r.get('entities',[])})),
                'current_native_chunk_link':'external exact body -> original ID -> frozen representation chunk map' if matches else 'not_available_exact_full_record',
                'relation_source_link':'inherited enclosing JSONL row source_id, not per-relationship provenance' if matches else 'not_available',
                'independent_publishing_sources':'not_available'}
            if not matches:
                spans=[]
                for n,r in enumerate(rows):
                    t=r['text']
                    if len(t)>=32 and t in d['text']:
                        s=d['text'].find(t);spans.append((s,s+len(t),r['source_id'],n+1))
                merged=[]
                for lo,hi,_,_ in sorted(spans):
                    if merged and lo<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],hi)
                    else:merged.append([lo,hi])
                row['exact_fragment_records']=len(spans);row['fragment_char_coverage']=sum(hi-lo for lo,hi in merged)/len(d['text'])
                fragments.append({'original_id':oid,'asset':system,'fragments':spans,'char_coverage':row['fragment_char_coverage'],
                    'not_counted_as_exact_complete_record':True,'source_consistency_not_assumed':True})
            else:row.update(exact_fragment_records='not_applicable',fragment_char_coverage='not_applicable')
            cov.append(row)
            for n,r in matches:
                for rel in r.get('relationships',[]):
                    pair=tuple(sorted([rel['source'],rel['target']]))
                    support=pairs[pair];sourceids={v['source_id'] for v in support};mapped={v for s in support for v in s['original_ids_exact_body']}
                    directed={(v['source'],v['target']) for v in support};keywords={v['keywords'] for v in support}
                    relations.append({'asset':system,'gold_original_id':oid,'gold_title':d['title'],'row_number':n+1,
                        'record_source_id':r['source_id'],'source_entity':rel['source'],'target_entity':rel['target'],
                        'keywords':rel.get('keywords','not_available'),'description':rel.get('description','not_available'),
                        'unordered_endpoint_support_records':len(support),'support_source_ids':json.dumps(sorted(sourceids)),
                        'distinct_record_source_ids':len(sourceids),'exact_mapped_support_original_ids':json.dumps(sorted(mapped)),
                        'distinct_exact_mapped_documents':len(mapped),'serialized_endpoint_orders':json.dumps(sorted(directed)),
                        'distinct_keyword_strings':len(keywords),'keywords_are_canonical_predicate':False,
                        'semantic_relation_direction':'not_available_unverified','native_weight':'not_available',
                        'independent_fact_sources':'not_available_not_inferred_from_record_count'})
        summary[system]={'path':str(path),'sha256':sha(path),'records':len(rows),
            'entity_records':sum(len(r.get('entities',[])) for r in rows),'relationship_records':sum(len(r.get('relationships',[])) for r in rows),
            'exact_body_matched_corpus_records':sum(r['text'] in textids for r in rows),'gold_exact_complete_body_documents':len(exact_gold),
            'gold_missing_exact_complete_body_ids':sorted(gold-exact_gold),'gold_entity_records':gold_entity_records,
            'gold_relation_records':gold_relation_records,'gold_documents_with_relationships':golds_with_rel,
            'all_gold_exact_complete_questions':sum(set(q['gold_original_passage_ids'])<=exact_gold for q in qs),
            'title_field_present':False,'endpoint_pairs_supported_by_multiple_record_sources':sum(len({s['source_id'] for s in v})>1 for v in pairs.values()),
            'endpoint_pairs_supported_by_multiple_exact_mapped_docs':sum(len({oid for s in v for oid in s['original_ids_exact_body']})>1 for v in pairs.values()),
            'fragment_only_diagnostics':fragments,'creation_model':'not_available','creation_prompt':'not_available','creation_commit':'not_available'}
    csv_write(out/'badgraph_gold_coverage.csv',cov);csv_write(out/'badgraph_relation_source_audit.csv',relations)
    write(out/'badgraph_asset_coverage.json',{'gold_documents':len(gold),'questions':len(qs),'assets':summary,'schemas':schemas,
        'no_conversion':True,'no_native_retrieval':True,'exact_match_definition':'raw full body byte-for-byte string equality, no entity-name proxy',
        'source_boundary':'row source_id identifies export record/chunk, not verified independent publisher'})
    comparison=[
        ('Entity records','name,type,description','node ID plus entity_type,description,source_id,file_path, metadata','可直接只读分析','names and descriptions useful; native ID/provenance missing'),
        ('Relationship records','source,target,keywords,description','graph edge description,keywords,weight,source_id and graph endpoints','可直接只读分析','endpoint occurrences observable; actual canonical predicate/direction unverified'),
        ('Document/Chunk ID','doc_N:K or doc_N.txt:K','body-derived doc-md5 and doc-scoped chunk-NNN','需要非原生转换','exact body join can map externally; fragments/IDs not assumed same native chunker'),
        ('source_id','only enclosing row source_id','entity/edge source_id plus entity_chunks/relation_chunks KV','可作为离线辅助特征','parent row associates relationship with text; not complete current merge provenance'),
        ('Relation weight','absent','native accumulated edge weight','不可安全复用','occurrence count is not saved native weight or independent source count'),
        ('Descriptions','per-record entity/relationship description','merged and sometimes LLM summarized descriptions','需要非原生转换','merging/order/model/summary state unknown'),
        ('Vector store','absent','NanoVectorDB with configured vectors and dimensions','不可安全复用','new vectors required; not current native extraction'),
        ('KV store','absent','full_docs,text_chunks,entity_chunks,relation_chunks,llm cache/status','需要非原生转换','cannot initialize complete native workspace directly'),
        ('Gleaning and merge state','absent','exact requests/model/history, extraction lists, summary and merge state','无法确认','public export cannot prove native processing equivalence'),
        ('Independent fact sources','absent','requires external publisher/source lineage verification','无法确认','multiple records do not establish independent publication')]
    csv_write(out/'badgraph_compatibility_matrix.csv',[{'component':a,'BadGraph_fields':b,'current_native_LightRAG':c,'classification':d,'boundary':e} for a,b,c,d,e in comparison])
    write(out/'badgraph_input_hashes.json',hashes)
    print(json.dumps({k:{x:v[x] for x in ['gold_exact_complete_body_documents','gold_entity_records','gold_relation_records','all_gold_exact_complete_questions']} for k,v in summary.items()}))

if __name__=='__main__':main()
