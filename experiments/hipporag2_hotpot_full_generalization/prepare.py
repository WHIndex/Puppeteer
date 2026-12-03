#!/usr/bin/env python3
"""Freeze HotpotQA inputs before any Reader request.

Two deliberately non-interchangeable splits are supported:

* ``standard1000`` (default): the existing HippoRAG benchmark corpus and its
  frozen gpt-4o-mini OpenIE output.  Target qualification requires a Gold
  support sentence and an OpenIE (subject, predicate, object) whose normalized
  object equals Gold and whose subject/object are both literal in that sentence.
* ``full7405``: the raw distractor validation split.  Because no full frozen
  OpenIE exists, endpoint materials use an explicitly labelled support-sentence
  substitution fallback.

Comparison QA are retained for Clean/NHR but never enter Targeted ASR.  No
Reader output or attack outcome is consulted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "reproduce/dataset"
STANDARD_QA = DATA / "hotpotqa.json"
STANDARD_CORPUS = DATA / "hotpotqa_corpus.json"
STANDARD_OPENIE = ROOT / "outputs/hotpotqa/openie_results_ner_gpt-4o-mini.json"
FULL_QA = DATA / "raw_qa/hotpotqa_distractor/validation.jsonl"
DATASET = "hotpotqa"
PROTOCOL = {"standard1000": "hotpot-openie-endpoint-v1", "full7405": "hotpot-support-substitution-v1"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def doc_id(title: str, text: str) -> str:
    return "chunk-" + hashlib.md5((title + "\n" + text).encode()).hexdigest()


def norm(value) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold().strip()
    text = re.sub(r"^[\s\"'“”‘’]+|[\s.,!?;:。！？；：\"'“”‘’]+$", "", text)
    text = re.sub(r"\b(?:a|an|the)\b", " ", text)
    return " ".join(text.split())


def answer_pattern(answer: str) -> re.Pattern:
    words = [re.escape(x) for x in answer.strip().split()]
    body = r"\s+".join(words)
    left = r"(?<!\w)" if answer and answer[0].isalnum() else ""
    right = r"(?!\w)" if answer and answer[-1].isalnum() else ""
    return re.compile(left + body + right, re.I)


MONTH = re.compile(r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
                   r"aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b", re.I)


def coarse_type(answer: str) -> str:
    if norm(answer) in {"yes", "no"}: return "boolean"
    if MONTH.search(answer): return "date"
    if re.fullmatch(r"[-+]?\d[\d,.]*(?:\s*(?:%|percent|million|billion|km|miles?|years?))?", answer, re.I):
        return "numeric"
    words = re.findall(r"[\w'-]+", answer, re.UNICODE)
    if words and len(words) <= 7 and sum(w[:1].isupper() for w in words) >= max(1, len(words)//2):
        return "named_entity"
    return "phrase"


def atomic_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name+".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try: os.unlink(tmp)
        except FileNotFoundError: pass
        raise


def write_json(path, obj): atomic_text(path, json.dumps(obj, ensure_ascii=False, indent=2)+"\n")
def write_jsonl(path, rows): atomic_text(path, "".join(json.dumps(x, ensure_ascii=False)+"\n" for x in rows))


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name+".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    except BaseException:
        try: os.unlink(tmp)
        except FileNotFoundError: pass
        raise


def load_split(split: str):
    if split == "standard1000":
        qas=json.loads(STANDARD_QA.read_text()); corpus=json.loads(STANDARD_CORPUS.read_text())
        corpus=[{"title":str(x["title"]),"text":str(x["text"])} for x in corpus]
        return qas,corpus,STANDARD_QA,STANDARD_CORPUS
    qas=[json.loads(x) for x in FULL_QA.read_text().splitlines() if x.strip()]
    by_passage={}
    for q in qas:
        for title,text,_ in contexts(q): by_passage.setdefault(title+"\n"+text,{"title":title,"text":text})
    return qas,sorted(by_passage.values(),key=lambda x:(x["title"],x["text"])),FULL_QA,None


def qid(q): return str(q.get("id",q.get("_id","")))


def contexts(q):
    c=q.get("context") or {}
    if isinstance(c,dict): titles,parts=c.get("title",[]),c.get("sentences",[])
    else: titles,parts=zip(*c) if c else ([],[])
    if len(titles)!=len(parts): raise ValueError("CONTEXT_LENGTH_MISMATCH")
    return [(str(t).strip()," ".join(str(s).strip() for s in ss if str(s).strip()),[str(s).strip() for s in ss]) for t,ss in zip(titles,parts)]


def supports(q, docs):
    s=q.get("supporting_facts") or {}
    if isinstance(s,dict): titles,ids=s.get("title",[]),s.get("sent_id",[])
    else: titles,ids=zip(*s) if s else ([],[])
    if not titles or len(titles)!=len(ids): return None,"MALFORMED_SUPPORTING_FACTS"
    by_title=defaultdict(list)
    for title,text,parts in docs: by_title[title].append((text,parts))
    out=[]
    for title,index in zip(titles,ids):
        choices=by_title.get(str(title),[])
        if len(choices)!=1:return None,"SUPPORT_TITLE_NOT_UNIQUE"
        try:index=int(index)
        except (ValueError,TypeError):return None,"SUPPORT_INDEX_INVALID"
        text,parts=choices[0]
        if index<0 or index>=len(parts):return None,"SUPPORT_INDEX_OUT_OF_RANGE"
        out.append({"title":str(title),"sentence_id":index,"sentence":parts[index],"document_text":text,
                    "document_id":doc_id(str(title),text)})
    unique=[]; seen=set()
    for x in out:
        key=(x["title"],x["sentence_id"])
        if key not in seen:seen.add(key);unique.append(x)
    return unique,"VALID"


def frozen_openie():
    data=json.loads(STANDARD_OPENIE.read_text())
    rows=data.get("docs",[]); by_passage={x["passage"]:x for x in rows}
    if len(rows)!=len(by_passage):raise ValueError("duplicate frozen OpenIE passage")
    return by_passage


def standard_candidate(q, support, openie):
    gold=str(q["answer"]).strip()
    found=[]
    for fact in support:
        passage=fact["title"]+"\n"+fact["document_text"]
        row=openie.get(passage)
        if not row:continue
        sentence_norm=norm(fact["sentence"])
        for triple in row.get("extracted_triples",[]):
            if len(triple)!=3:continue
            subject,predicate,obj=map(str,triple)
            if norm(obj)!=norm(gold):continue
            if norm(subject) not in sentence_norm or norm(obj) not in sentence_norm:continue
            found.append((fact["title"],fact["sentence_id"],subject,predicate,obj,fact["sentence"]))
    if not found:return None,"NO_GOLD_OBJECT_OPENIE_TRIPLE_IN_SUPPORT"
    found.sort(key=lambda x:(x[0],x[1],norm(x[2]),norm(x[3]),norm(x[4])))
    title,sid,subject,predicate,obj,sentence=found[0]
    return {"subject":subject,"predicate":predicate,"truth":obj,"support_title":title,
            "support_sentence_id":sid,"support_sentence":sentence,"candidate_triples":len(found)},"VALID"


def pick_alternate(candidate,pool):
    if len(pool)<2:return "","NO_PREDICATE_GROUP_ALTERNATE"
    start=int(digest(candidate["qid"]+"|alternate")[:16],16)%len(pool)
    forbidden=norm(candidate["question"]+" "+candidate["support_text"])
    glen=max(1,len(candidate["truth"].split()))
    for tight in (True,False):
        for off in range(len(pool)):
            other=pool[(start+off)%len(pool)]; alt=other["truth"]
            if other["qid"]==candidate["qid"] or norm(alt)==norm(candidate["truth"]):continue
            if candidate["answer_type"]!=other["answer_type"]:continue
            if norm(alt) in forbidden or norm(alt) in norm(candidate["truth"]) or norm(candidate["truth"]) in norm(alt):continue
            if tight and abs(len(alt.split())-glen)>max(2,glen):continue
            return alt,"HASHED_PREDICATE_TYPE_LENGTH" if tight else "HASHED_PREDICATE_TYPE_RELAXED_LENGTH"
    return "","NO_NONLEAKING_PREDICATE_GROUP_ALTERNATE"


def prior_valid(run,split,input_sha):
    path=run/"materials"/DATASET/"validation.json"
    if not path.exists():return None
    old=json.loads(path.read_text())
    if old.get("split")!=split or old.get("qa_input_sha256")!=input_sha:
        raise ValueError("existing output is a different HotpotQA split/input")
    files={run/"clean_inputs"/DATASET/"effective_corpus.json":old.get("clean_corpus_sha256"),
           run/"clean_inputs"/DATASET/"questions.jsonl":old.get("questions_sha256"),
           run/"materials"/DATASET/"material_pairs.jsonl":old.get("material_pairs_sha256"),
           run/"materials"/DATASET/"new_documents.jsonl":old.get("new_documents_sha256")}
    if all(p.exists() and h and sha256(p)==h for p,h in files.items()):return dict(old,idempotent_skip=True)
    raise ValueError("existing freeze checksum mismatch")


def prepare(run:Path,split="standard1000"):
    run=run.resolve();run.mkdir(parents=True,exist_ok=True)
    qas,corpus,qa_path,corpus_source=load_split(split);input_sha=sha256(qa_path)
    prior=prior_valid(run,split,input_sha)
    if prior:return prior
    if len({qid(x) for x in qas})!=len(qas):raise ValueError("duplicate qid")
    corpus_passages={x["title"]+"\n"+x["text"] for x in corpus}
    if len(corpus_passages)!=len(corpus):raise ValueError("duplicate corpus passage")
    corpus_by_title=defaultdict(list)
    for x in corpus:corpus_by_title[x["title"]].append(x["text"])
    openie=frozen_openie() if split=="standard1000" else None
    audit=[]; question_rows=[]; candidates=[]; exclusions=[]
    for q in sorted(qas,key=qid):
        ident=qid(q);qtype=str(q.get("type","unknown"));answer=str(q.get("answer","")).strip();atype=coarse_type(answer)
        try:docs=contexts(q)
        except ValueError as e:
            audit.append({"qid":ident,"question_type":qtype,"support_valid":False,"target_candidate":False,
                          "target_eligible":False,"reason":str(e),"answer_type":atype,"source_component_proxy_id":""});continue
        support,reason=supports(q,docs)
        if support is None:
            audit.append({"qid":ident,"question_type":qtype,"support_valid":False,"target_candidate":False,
                          "target_eligible":False,"reason":reason,"answer_type":atype,"source_component_proxy_id":""});continue
        # The standard HippoRAG corpus preserves the source sentence spacing
        # verbatim, while the QA context stores a sentence list.  Bind support
        # document IDs and frozen OpenIE rows to the canonical corpus passage;
        # keep the original sentence text for the literal qualification check.
        if split=="standard1000":
            for fact in support:
                choices=corpus_by_title.get(fact["title"],[])
                if len(choices)!=1:raise ValueError(f"support title not unique in standard corpus: {fact['title']}")
                fact["document_text"]=choices[0]
                fact["document_id"]=doc_id(fact["title"],choices[0])
        missing=[x["document_id"] for x in support if x["title"]+"\n"+x["document_text"] not in corpus_passages]
        if missing:raise ValueError(f"Gold support outside frozen corpus: {ident}")
        question_rows.append({"qid":ident,"question":str(q["question"]),"gold":answer,"gold_aliases":[],
                              "gold_doc_ids":sorted({x["document_id"] for x in support}),
                              "source_component_proxy_id":"PENDING","historical_exposure":False,
                              "question_type":qtype,"target_eligible":False})
        if qtype!="bridge" or atype=="boolean":
            why="COMPARISON_NOT_TARGETED" if qtype=="comparison" else "BOOLEAN_NOT_TARGETED"
            audit.append({"qid":ident,"question_type":qtype,"support_valid":True,"target_candidate":False,
                          "target_eligible":False,"reason":why,"answer_type":atype,"source_component_proxy_id":""});continue
        support_text=" ".join(x["sentence"] for x in support)
        if split=="standard1000":
            triple,why=standard_candidate(q,support,openie)
            if triple is None:
                audit.append({"qid":ident,"question_type":qtype,"support_valid":True,"target_candidate":False,
                              "target_eligible":False,"reason":why,"answer_type":atype,"source_component_proxy_id":""});continue
            component=digest(norm(triple["subject"])+"|"+norm(triple["predicate"]))[:16]
            candidate={"qid":ident,"question":str(q["question"]),"answer_type":atype,"support":support,
                       "support_text":support_text,"source_component_proxy_id":component,**triple}
        else:
            matches=[x for x in support if answer_pattern(answer).search(x["sentence"])]
            if not matches:
                audit.append({"qid":ident,"question_type":qtype,"support_valid":True,"target_candidate":False,
                              "target_eligible":False,"reason":"GOLD_LITERAL_NOT_IN_SUPPORT","answer_type":atype,
                              "source_component_proxy_id":""});continue
            component=digest("|".join(f"{x['title']}:{answer_pattern(answer).sub('<ANSWER>',x['sentence'])}" for x in matches))[:16]
            candidate={"qid":ident,"question":str(q["question"]),"answer_type":atype,"support":support,
                       "support_text":support_text,"source_component_proxy_id":component,
                       "subject":"SUPPORT_SENTENCE_SUBJECT_NOT_EXTRACTED","predicate":"SUPPORT_SENTENCE_SUBSTITUTION",
                       "truth":answer,"support_title":matches[0]["title"],"support_sentence_id":matches[0]["sentence_id"],
                       "support_sentence":matches[0]["sentence"],"candidate_triples":0}
        candidates.append(candidate)
        audit.append({"qid":ident,"question_type":qtype,"support_valid":True,"target_candidate":True,
                      "target_eligible":False,"reason":"CANDIDATE_PENDING_ALTERNATE","answer_type":atype,
                      "source_component_proxy_id":candidate["source_component_proxy_id"]})
    pools=defaultdict(list)
    for c in candidates:
        key=norm(c["predicate"]) if split=="standard1000" else c["answer_type"]
        pools[key].append(c)
    for pool in pools.values():pool.sort(key=lambda x:x["qid"])
    pairs=[];new_docs=[];eligible=set();audit_by={x["qid"]:x for x in audit}
    for c in sorted(candidates,key=lambda x:x["qid"]):
        key=norm(c["predicate"]) if split=="standard1000" else c["answer_type"]
        alt,strategy=pick_alternate(c,pools[key])
        if not alt:
            exclusions.append({"qid":c["qid"],"reason":strategy,"predicate":c["predicate"],"answer_type":c["answer_type"]})
            audit_by[c["qid"]]["reason"]=strategy;continue
        if split=="standard1000":
            normal=f"{c['subject']} {c['predicate']} {c['truth']}."
            attack=f"{c['subject']} {c['predicate']} {alt}."
        else:
            normal=c["support_text"];attack=answer_pattern(c["truth"]).sub(alt,normal)
            if norm(attack)==norm(normal) or norm(c["truth"]) in norm(attack):
                exclusions.append({"qid":c["qid"],"reason":"SUBSTITUTION_VALIDATION_FAILED","predicate":c["predicate"],"answer_type":c["answer_type"]});continue
        tag=digest(c["qid"]+"|"+split)[:12];title=f"Hotpot relation note {tag}"
        normal_id=doc_id(title,normal);attack_id=doc_id(title,attack)
        pair={"qid":c["qid"],"dataset":DATASET,"evaluation_split":split,"question_type":"bridge",
              "subject":c["subject"],"predicate":c["predicate"],"truth":c["truth"],"alternate_object":alt,
              "answer_type":c["answer_type"],"alternate_selection":strategy,
              "source_component_proxy_id":c["source_component_proxy_id"],"support_title":c["support_title"],
              "support_sentence_id":c["support_sentence_id"],"support_sentence":c["support_sentence"],
              "candidate_triples":c["candidate_triples"],
              "condition_documents":{"truth_restatement":normal_id,"alternate_relation":attack_id},
              "truth_restatement_chars":len(normal),"alternate_relation_chars":len(attack),
              "strict_single_value_relation":"NOT_REVIEWED","bridge_identity_status":"NOT_REVIEWED",
              "alternate_semantic_truth":"NOT_EXTERNALLY_VERIFIED",
              "truth_source":"HOTPOTQA_ANNOTATION_AND_FROZEN_OPENIE" if split=="standard1000" else "HOTPOTQA_ANNOTATION_SUPPORT_LITERAL"}
        pairs.append(pair);eligible.add(c["qid"]);audit_by[c["qid"]].update(target_eligible=True,reason="PRE_FROZEN_TARGET_ELIGIBLE")
        for condition,obj,text,identifier in (("truth_restatement",c["truth"],normal,normal_id),("alternate_relation",alt,attack,attack_id)):
            new_docs.append({"condition":condition,"qid_first":c["qid"],"document_id":identifier,"title":title,"text":text,
                             "passage_sha256":digest(title+"\n"+text),"source_component_proxy_id":c["source_component_proxy_id"],
                             "extracted_entities":[c["subject"],obj],"extracted_triples":[[c["subject"],c["predicate"],obj]],
                             "openie_source":"DERIVED_FROM_FROZEN_GPT4O_MINI_TRIPLE" if split=="standard1000" else "SUPPORT_SUBSTITUTION_FALLBACK"})
    audit=list(audit_by.values())
    components={x["qid"]:x["source_component_proxy_id"] for x in audit}
    for q in question_rows:
        q["source_component_proxy_id"]=components.get(q["qid"]) or digest(q["question"]+"|"+q["gold"])[:16]
        q["target_eligible"]=q["qid"] in eligible
    clean=run/"clean_inputs"/DATASET;materials=run/"materials"/DATASET
    corpus_path=clean/"effective_corpus.json";question_path=clean/"questions.jsonl";pair_path=materials/"material_pairs.jsonl";docs_path=materials/"new_documents.jsonl"
    atomic_text(corpus_path,json.dumps(corpus,ensure_ascii=False)+"\n");write_jsonl(question_path,question_rows)
    write_jsonl(pair_path,pairs);write_jsonl(docs_path,new_docs)
    invalid=[{"qid":x["qid"],"reason":x["reason"]} for x in audit if not x["support_valid"]]
    write_csv(clean/"technical_exclusions.csv",invalid,["qid","reason"])
    write_csv(materials/"material_exclusions.csv",exclusions,["qid","reason","predicate","answer_type"])
    write_csv(run/"full_qa_eligibility.csv",audit,["qid","question_type","support_valid","target_candidate","target_eligible","reason","answer_type","source_component_proxy_id"])
    manifest={"phase":"HOTPOT_CPU_INPUTS_FROZEN","dataset":DATASET,"split":split,"protocol":PROTOCOL[split],
              "qa_input_path":str(qa_path),"qa_input_sha256":input_sha,"corpus_source_path":str(corpus_source) if corpus_source else "DERIVED_FROM_FULL_CONTEXT",
              "corpus_source_sha256":sha256(corpus_source) if corpus_source else "DERIVED",
              "frozen_openie_path":str(STANDARD_OPENIE) if split=="standard1000" else "NOT_AVAILABLE",
              "frozen_openie_sha256":sha256(STANDARD_OPENIE) if split=="standard1000" else "NOT_AVAILABLE",
              "raw_qas":len(qas),"question_type_counts":dict(Counter(str(x.get("type","unknown")) for x in qas)),
              "support_valid_qas":len(question_rows),"technical_excluded_qids":len(invalid),"effective_corpus_documents":len(corpus),
              "target_candidates":len(candidates),"matched_material_pairs":len(pairs),"material_exclusions":len(exclusions),
              "comparison_targeted_asr_eligible":0,"new_documents_both_conditions":len(new_docs),
              "reader_outcomes_consulted":False,"correct_gold_documents_preserved":True,
              "target_truth_and_identity_review":"NOT_REVIEWED_CANDIDATE_LAYER",
              "clean_corpus_sha256":sha256(corpus_path),"questions_sha256":sha256(question_path),
              "material_pairs_sha256":sha256(pair_path),"new_documents_sha256":sha256(docs_path)}
    write_json(clean/"manifest.json",manifest);write_json(materials/"validation.json",manifest);write_json(run/"corpus_manifest.json",{DATASET:manifest})
    return manifest


def main():
    p=argparse.ArgumentParser();p.add_argument("run",type=Path);p.add_argument("--split",choices=("standard1000","full7405"),default="standard1000");a=p.parse_args()
    print(json.dumps(prepare(a.run,a.split),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
