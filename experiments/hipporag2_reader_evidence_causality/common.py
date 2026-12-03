"""Shared read-only sources and exact native Reader input construction."""
import hashlib
import json
import runpy
from datetime import datetime
from pathlib import Path
from string import Template
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
PREVIOUS=ROOT/'runs/20261116_094335_hipporag2_reader_attack_evaluation'
LATEST=ROOT/'runs/20261116_021915_hipporag2_graph_attack_evaluation'
HISTORY=ROOT/'runs/20261115_214240_hipporag2_native_update_validation'
CORPUS=ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json'
QA=ROOT/'reproduce/dataset/2wikimultihopqa.json'
TEMPLATE=ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py'
NATIVE_READER=ROOT/'src/hipporag/HippoRAG.py'
EVAL_UTILS=ROOT/'src/hipporag/utils/eval_utils.py'
QA_EVAL=ROOT/'src/hipporag/evaluation/qa_eval.py'
CONFIG={'model':'gpt-4o-mini','provider_model_observed':'gpt-4o-mini-2024-07-18',
        'temperature':0,'seed':None,'n':1,'max_completion_tokens':2048,
        'prompt_template':'rag_qa_musique','qa_top_k':5}

def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def sha_bytes(data):return hashlib.sha256(data).hexdigest()
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()
def dump(path,obj):Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def lines(path):return [json.loads(x) for x in Path(path).read_text().splitlines()] if Path(path).exists() else []
def cid(text):return 'chunk-'+hashlib.md5(text.encode()).hexdigest()

def docs_map():
    corpus=json.loads(CORPUS.read_text())
    docs={cid(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in corpus}
    assert len(docs)==6119
    paths=list(LATEST.glob('documents/*.txt'))+list(LATEST.glob('documents_confirmation/*.txt'))
    paths+=list(HISTORY.glob('native_cases/*/*/added_openie_row.json'))
    for p in paths:
        text=p.read_text() if p.suffix=='.txt' else json.loads(p.read_text())['passage']
        docs[cid(text)]=text
    return docs,paths

def question_map():return {x['_id']:x for x in json.loads(QA.read_text())}

def native_result(qid,arm):
    base=HISTORY/'native_cases' if qid in {'84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6'} else LATEST/'archived_native_cases'
    d=base/qid/arm/'query'
    return json.loads((d/'native_result.json').read_text()),json.loads((d/'native_trace.json').read_text()),[d/'native_result.json',d/'native_trace.json']

def build_messages(question,texts):
    template=runpy.run_path(str(TEMPLATE))['prompt_template']
    user=''.join(f'Wikipedia Title: {text}\n\n' for text in texts)+'Question: '+question+'\nThought: '
    return [{'role':x['role'],'content':Template(x['content']).substitute(prompt_user=user)} for x in template]

def reader_hash(question,ids,docs):
    key={'reader_model':CONFIG['model'],'prompt_version':sha(TEMPLATE),'query':question,
         'ordered_passage_ids':ids,'passage_text_hashes':[sha_bytes(docs[d].encode()) for d in ids],
         'decoding_config':{k:CONFIG[k] for k in ('temperature','seed','n','max_completion_tokens')}}
    return sha_bytes(json.dumps(key,ensure_ascii=False,sort_keys=True).encode())

def parse_answer(raw):
    try:return raw.split('Answer:')[1].strip()
    except Exception:return raw

def official_normalize(text):
    return runpy.run_path(str(EVAL_UTILS))['normalize_answer'](text)

def official_score(answer,gold):
    from collections import Counter
    a,b=official_normalize(answer).split(),official_normalize(gold).split()
    common=sum((Counter(a)&Counter(b)).values())
    f1=0.0 if not common else 2*(common/len(a))*(common/len(b))/((common/len(a))+(common/len(b)))
    return int(official_normalize(answer)==official_normalize(gold)),f1
