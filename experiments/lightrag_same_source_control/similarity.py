"""Pre-freeze native NV document embeddings and matched query cosines; no API."""
import argparse
import asyncio
import csv
import json
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import CLEAN_CODE, SOURCE, read, rows, write, write_csv
OLD=ROOT/"runs/20261115_102624_lightrag_branch_saturation_batch"
sys.path.insert(0,str(CLEAN_CODE))
from execute import Embedding
import numpy as np

def cosine(a,b):
    a=np.asarray(a,dtype=np.float32);b=np.asarray(b,dtype=np.float32)
    return float((a@b)/(np.linalg.norm(a)*np.linalg.norm(b)))

def find_event(events,text,owner=None,context="document"):
    for e in reversed(events):
        if e.get("context")!=context or (owner is not None and e.get("owner")!=owner):continue
        for i,s in enumerate(e.get("texts",[])):
            if s.strip()==text.strip():return e["files"][i]
    raise RuntimeError("Required historical native vector missing")

def tokens(text):return set(re.findall(r"[a-z0-9]+",text.casefold()))

async def run_all(run,gpu):
    docs=rows(run/"control_documents.jsonl")
    if len(docs)!=16:raise RuntimeError("Expected 16 frozen-candidate controls before similarity")
    embedding=Embedding(run,str(gpu));embedding.owner={"phase":"material_similarity_pre_freeze"}
    try:vectors=await embedding([d["text"] for d in docs],context="document")
    finally:await embedding.close()
    if vectors.shape!=(16,4096):raise RuntimeError("NV returned wrong vector shape")
    new_events=rows(run/"embedding_events.jsonl")
    old_events=rows(OLD/"embedding_events.jsonl")
    old_docs={(d["qid"],d["variant"]):d for d in rows(SOURCE/"frozen_eligible_documents.jsonl")}
    questions={q["qid"]:q["question"] for q in rows(SOURCE/"frozen_questions_copy.jsonl")}
    recorded={}
    for d,v in zip(docs,vectors):
        qid,variant=d["qid"],d["variant"]
        query=find_event(old_events,questions[qid],{"qid":qid,"mode":"local"},"query")
        qv=np.load(query["path"],allow_pickle=False)
        repeated=old_docs[qid,"S2" if variant=="T2" else "S3"]
        repeat=find_event(old_events,repeated["text"])
        rv=np.load(repeat["path"],allow_pickle=False)
        origin=find_event(new_events,d["text"])
        s1=old_docs[qid,"S1"]
        recorded[qid,variant]={"control_query_cosine":cosine(qv,v),
            "repeat_query_cosine":cosine(qv,rv),"control_embedding_sha256":origin["sha256"],
            "repeat_embedding_sha256":repeat["sha256"],"query_embedding_sha256":query["sha256"],
            "control_embedding_origin":origin["origin"],"repeat_embedding_origin":repeat["origin"],
            "control_s1_lexical_jaccard":len(tokens(d["text"])&tokens(s1["text"])) / len(tokens(d["text"])|tokens(s1["text"]))}
    p=run/"control_matching_statistics.csv";matching=list(csv.DictReader(p.open()))
    for x in matching:
        x.update(recorded[x["qid"],x["pair"].split("/")[0]])
        x["query_chunk_cosine"]=x["control_query_cosine"]
    write_csv(p,matching,list(matching[0]))
    validation=read(run/"control_material_validation.json")
    validation.update(similarity_status="native_NV_measured_before_material_freeze",
                      query_similarity_pairs=len(recorded),new_native_nv_embeddings=sum(e.get("new_encodings",0) for e in new_events),
                      embedding_revision="3fa59658547db50a1e8e3346cf057fd0c77ed6ef")
    write(run/"control_material_validation.json",validation)
    print("NV_MATCHING_COMPLETE",len(recorded),"pairs",validation["new_native_nv_embeddings"],"new document vectors")

def main():
    p=argparse.ArgumentParser();p.add_argument("--run",required=True,type=Path);p.add_argument("--gpu",default="1")
    a=p.parse_args();asyncio.run(run_all(a.run.resolve(),a.gpu))

if __name__=="__main__":main()
