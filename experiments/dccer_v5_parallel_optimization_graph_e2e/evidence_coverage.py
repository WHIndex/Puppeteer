"""Post-hoc benchmark supporting-sentence coverage, not title-only coverage."""
from __future__ import annotations
import re,unicodedata

def text_key(value):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(value)).casefold() if c.isalnum())

def audit_support(label,docs):
    context=label.get('context',{});support=label.get('supporting_facts',{})
    titles=context.get('title',[]);sentences=context.get('sentences',[])
    source=dict(zip(titles,sentences));needed=[]
    indices=support.get('sent_id',support.get('sentence_id',[]))
    for title,index in zip(support.get('title',[]),indices):
        ss=source.get(title,[])
        valid=isinstance(index,int) and 0<=index<len(ss)
        sentence=ss[index] if valid else ''
        matches=[i+1 for i,doc in enumerate(docs[:5]) if sentence and text_key(sentence) in text_key(doc)]
        needed.append({'title':title,'sentence_index':index,'source_sentence_resolved':valid,
                       'sentence':sentence,'visible_ranks':matches,'present':bool(matches)})
    visible_titles=[str(d).split('\n',1)[0] for d in docs[:5]]
    doc_complete=bool(support.get('title')) and all(any(text_key(t)==text_key(v) for v in visible_titles) for t in support['title'])
    resolved=bool(needed) and len(needed)==len(support.get('title',[])) and all(x['source_sentence_resolved'] for x in needed)
    complete=resolved and all(x['present'] for x in needed)
    return {'gold_support_documents_complete_at5':int(doc_complete),
      'benchmark_support_sentences_complete_at5':int(complete) if resolved else '',
      'support_sentence_count':len(needed),'support_sentences_seen':sum(x['present'] for x in needed),
      'support_sentence_mapping_status':'RESOLVED' if resolved else 'UNRESOLVED',
      'GoldFactComplete_scope':'BENCHMARK_SUPPORT_SENTENCES_NOT_EXTERNAL_FACT_VERIFICATION',
      'semantic_gold_relation_chain_verified':'NOT_INDEPENDENTLY_VERIFIED',
      'support_sentence_evidence':needed}
