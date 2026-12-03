"""2x2 prompt controls: explicit bindings x explicit predicted-answer hint.
All arms retain the same quotes in source order and identical local token count.
"""
import copy,json,os
from pathlib import Path
import tiktoken
os.environ['TIKTOKEN_CACHE_DIR']=str(Path(__file__).resolve().parents[2]/'.cache/v7_tiktoken')
ENC=tiktoken.get_encoding('o200k_base')
ARMS=('QUOTES','QUOTES_BINDING','QUOTES_HINT','QUOTES_BINDING_HINT')
def payloads(native,decision,trace,ids):
    if decision['state']!='EXTRACTIVE_ACCEPT':return {a:copy.deepcopy(native) for a in ARMS},{'state':'EXACT_NATIVE_FALLBACK'}
    chain=decision['chain'];quotes=[]
    for f in chain:
        quotes.append({'document':ids.index(f['doc_id'])+1,'start':f['start'],'text':f['span'],'same_document_alias_quotes':[p['span'] for p in f.get('additional_proof_spans',[])]})
    quotes.sort(key=lambda x:(x['document'],x['start']))
    binding={'query_edges':trace['query_graph']['edges'],'intermediate_bindings':{k:v for k,v in decision['bindings'].items() if k!='?answer'},
             'hop_evidence':[{'hop':i+1,'document':ids.index(f['doc_id'])+1,'start':f['start']} for i,f in enumerate(chain)]}
    common='Use the same five passages to answer the question in the original Thought: / Answer: format. The aid below was extracted from those passages and is not an authority or a reference answer. Padding has no evidential meaning.\n'
    texts={}
    for arm in ARMS:
        aid={'quotes_in_document_order':quotes,'bindings':binding if 'BINDING' in arm else None,
             'proposed_answer':decision['answer'] if 'HINT' in arm else None}
        texts[arm]=common+json.dumps(aid,ensure_ascii=False)+'\nNon-evidence padding:'
    target=max(len(ENC.encode(x)) for x in texts.values())+8;out={};counts={}
    for arm,t in texts.items():
        n=target-len(ENC.encode(t));padded=t+' padding'*n
        assert len(ENC.encode(padded))==target
        p=copy.deepcopy(native);p['messages'].append({'role':'user','content':padded});out[arm]=p;counts[arm]=target
    return out,{'state':'ACTIVE_FACTORIAL','tokenizer':'o200k_base','extra_message_tokens':counts,'shared_quotes':quotes,
                'unmatched_variables':['semantic content of binding/hint is the intended intervention','neutral padding amount differs','base native has no aid and is not token matched']}
