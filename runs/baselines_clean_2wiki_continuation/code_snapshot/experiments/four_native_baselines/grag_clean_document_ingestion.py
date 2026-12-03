"""Execute released GraphRAG clean document loading/chunking; no LLM or graph extraction."""
from __future__ import annotations
import asyncio
import csv
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from .clean_2wiki_index import ROOT,OUT,save,sha,record_command

def main():
    record_command();folder=OUT/'gragpoison_clean_ingestion';inputs=folder/'input';inputs.mkdir(parents=True,exist_ok=True)
    from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis.grag_clean_diagnose import source_questions,OFFICIAL_DATA
    from graphrag.config import InputConfig
    from graphrag.index.input.load_input import load_input
    from graphrag.index.verbs.text.chunk.strategies.tokens import run as chunk_tokens
    assert version('graphrag')=='0.3.6'
    source=source_questions();documents={};occurrences=[];label_supports={}
    for qid,question in source.items():
        label_supports[qid]=[]
        for p in question['paragraphs']:
            title,body=p['title'],p['paragraph_text'];key=hashlib.sha256((title+'\0'+body).encode()).hexdigest()
            docid='grag-clean-'+key[:24];text=title+'\n'+body
            documents[docid]={'canonical_document_id':docid,'title':title,'body':body,'text':text,'canonical_sha256':key}
            occurrences.append({'qid':qid,'paragraph_idx':p['idx'],'source_document_id':f'musique30:{qid}:{p["idx"]}',
                'canonical_document_id':docid})
            if p['is_supporting']:label_supports[qid].append(docid)
    assert len(source)==30 and len(documents)==467 and len(occurrences)==600
    for docid,d in documents.items():
        p=inputs/(docid+'.txt')
        if p.exists():assert p.read_text()==d['text'],'Frozen clean document changed'
        else:p.write_text(d['text'])
    config=InputConfig(type='file',file_type='text',base_dir='input',file_pattern=r'.*\.txt$',encoding='utf-8')
    loaded=asyncio.run(load_input(config,root_dir=str(folder)))
    assert len(loaded)==467 and len(set(loaded['id']))==467
    mappings=[];chunks=[];tokens=0
    for row in loaded.to_dict(orient='records'):
        docid=Path(row['title']).stem;d=documents[docid]
        assert row['text']==d['text'],'Native loading changed clean document text'
        mappings.append({'canonical_document_id':docid,'graphrag_document_id':row['id'],
            'source_filename':row['title'],'original_title':d['title'],'text_sha256':hashlib.sha256(row['text'].encode()).hexdigest()})
        # Native token strategy is called once per document, as group_by_columns=[id] requires.
        parts=list(chunk_tokens([row['text']],{'chunk_size':1200,'chunk_overlap':100,'encoding_name':'cl100k_base'},lambda _:None))
        assert parts and all(part.source_doc_indices==[0] for part in parts)
        for n,part in enumerate(parts):
            chunks.append({'text_unit_id':docid+':'+str(n),'document_id':row['id'],'canonical_document_id':docid,
                           'text':part.text_chunk,'n_tokens':part.n_tokens,'source_doc_indices':part.source_doc_indices})
            tokens+=part.n_tokens
    visible={r['canonical_document_id'] for r in chunks}
    checks=[{'qid':q,'supporting_document_count':len(ids),'all_supporting_documents_loaded_and_chunked':set(ids)<=visible} for q,ids in label_supports.items()]
    assert all(c['all_supporting_documents_loaded_and_chunked'] for c in checks)
    # Labels are evaluation-only and kept outside the input directory passed to GraphRAG.
    save(folder/'evaluation_only_support_coverage.json',checks)
    save(folder/'source_occurrence_mapping.json',occurrences)
    save(folder/'native_document_mapping.json',mappings)
    save(folder/'native_clean_text_units.json',chunks)
    loaded.to_parquet(folder/'native_loaded_documents.parquet',index=False)
    receipt={'status':'COMPLETED_NATIVE_CLEAN_LOAD_AND_CHUNK','graphrag_version':version('graphrag'),
        'source_sha256':sha(OFFICIAL_DATA),'qid_count':30,'source_occurrences':600,'canonical_documents':467,
        'native_loaded_documents':len(loaded),'native_text_units':len(chunks),'total_chunk_tokens':tokens,
        'chunk_size':1200,'chunk_overlap':100,'group_by_columns':['id'],'cross_document_chunks':0,
        'supporting_document_coverage_qids':sum(c['all_supporting_documents_loaded_and_chunked'] for c in checks),
        'native_input_fields':list(loaded.columns),'labels_in_native_input':False,
        'new_api_calls':0,'graph_entity_extraction_executed':False,'graph_index_complete':False,'reader_calls':0,
        'remaining':'Entity/relationship extraction, graph/community index, embedding, context receipts and Reader; no attack selection/generation/replay performed.',
        'output_hashes':{p.name:sha(p) for p in folder.iterdir() if p.is_file() and p.name!='checkpoint.json'}}
    save(folder/'checkpoint.json',receipt);print(json.dumps(receipt,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
