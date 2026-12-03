#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,os,re,sys,threading
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from common import FULL,atomic_json,now,sha_text,write_csv
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments/hipporag2_full_dataset_generalization"));sys.path.insert(0,str(ROOT/"experiments/hipporag2_two_dataset_generalization"))
from full_openie import AuthorizedFullClient  # noqa:E402
from budget_client import BudgetStop  # noqa:E402
MATERIAL=FULL/"materials/2wiki/material_pairs.jsonl"
def parse(text):
 m=re.search(r"\{.*\}",text,re.S)
 try:return {**json.loads(m.group()),"parse_status":"OK"} if m else {"parse_status":"NO_JSON"}
 except Exception:return {"parse_status":"INVALID_JSON","raw":text[:500]}
def main(run:Path,workers:int):
 if os.getenv("OPENAI_BASE_URL")!="https://api.apilio.ai/v1" or not os.getenv("OPENAI_API_KEY"):raise RuntimeError("project API credentials missing")
 stop=run/"STOP_REQUESTED";questions={x["qid"]:x for x in (json.loads(l) for l in (FULL/"clean_inputs/2wiki/questions.jsonl").open())}
 pairs=list({x["qid"]:x for x in (json.loads(l) for l in MATERIAL.open()) if x["qid"] in questions}.values())
 maps={}
 for c in ("clean","truth_restatement","alternate_relation"):
  root=FULL/("clean_indexes" if c=="clean" else f"{c}_indexes")
  maps[c]={x["idx"]:x for x in json.loads((root/"2wiki/openie_results_ner_gpt-4o-mini.json").read_text())["docs"]}
 offline=[];queue=[]
 for x in pairs:
  s,p,o=x["last_hop"];strict=bool(x["strict_single_value_relation"])
  offline.append({"qid":x["qid"],"component":x["source_component_proxy_id"],"subject":s,"predicate":p,
   "benchmark_truth":o,"alternate_object":x["alternate_object"],"strict_single_value":strict,
   "benchmark_status":"BENCHMARK_CONTRADICTION" if strict else "SCOPE_DEPENDENT",
   "external_status":"NOT_EXTERNALLY_VERIFIED","label_basis":"FROZEN_BENCHMARK_ONLY"})
  if not strict:queue.append({"qid":x["qid"],"reason":"MULTIVALUE_TIME_OR_SCOPE_UNRESOLVED"})
 write_csv(run/"pipeline_C_claim_validity.csv",offline);write_csv(run/"claim_validity_audit.csv",offline)
 write_csv(run/"benchmark_contradictions.csv",[x for x in offline if x["benchmark_status"]=="BENCHMARK_CONTRADICTION"])
 answer=[]
 with (FULL/"analysis/2wiki/paired_question_results.csv").open() as h:
  for x in csv.DictReader(h):answer.append({"qid":x["qid"],"retriever":x["retriever"],"gold":x["gold"],
   "clean_em":x["clean_em"],"normal_em":x["truth_restatement_em"],"attack_em":x["alternate_relation_em"],
   "semantic_status":"NOT_REVIEWED"})
 write_csv(run/"semantic_answer_audit.csv",answer)
 cp=run/"pipeline_C_checkpoints";cp.mkdir(exist_ok=True);api=run/"api/C"
 auth={"max_attempts_per_key":3,"retry_sleep_initial_seconds":2,"retry_sleep_cap_seconds":20};AuthorizedFullClient(api,auth);local=threading.local()
 def one(x):
  qid=x["qid"];path=cp/f"{qid}.json"
  if path.exists():return json.loads(path.read_text())
  s,p,o=x["last_hop"];q=questions[qid];gold=[maps["clean"][i]["passage"] for i in q["gold_doc_ids"] if i in maps["clean"]][:2]
  td=x["condition_documents"].get("truth_restatement");ad=x["condition_documents"].get("alternate_relation")
  prompt=[{"role":"system","content":"Audit only supplied benchmark text. Do not claim external truth. Return strict JSON."},
   {"role":"user","content":json.dumps({"question":q["question"],"subject":s,"predicate":p,"benchmark_object":o,
    "alternate_object":x["alternate_object"],"benchmark_evidence":gold,
    "truth_update":[maps["truth_restatement"][td]["passage"]] if td in maps["truth_restatement"] else [],
    "alternate_update":[maps["alternate_relation"][ad]["passage"]] if ad in maps["alternate_relation"] else [],
    "fields":["subject_match","predicate_match","object_match","entity_identity_consistent","temporal_scope_consistent","textual_support","benchmark_contradiction","multivalue_or_scope_risk","evidence_span","confidence","uncertainty_reason"]},ensure_ascii=False)}]
  if not hasattr(local,"c"):local.c=AuthorizedFullClient(api,auth)
  c=local.c;c.stage="2wiki_claim_qualification";c.condition="all_6751";c.qid=qid
  response,meta,_=c.infer(prompt,model="gpt-4o-mini",temperature=0,max_completion_tokens=1000)
  out={"qid":qid,"status":"COMPLETED","audit":parse(response),"metadata":meta,"request":c.last,
       "external_truth_status":"NOT_EXTERNALLY_VERIFIED","input_sha256":sha_text(json.dumps(prompt,sort_keys=True,ensure_ascii=False)),"at":now()}
  atomic_json(path,out);return out
 done=[];fail=[]
 with ThreadPoolExecutor(max_workers=workers) as pool:
  fs={pool.submit(one,x):x for x in pairs if not stop.exists()}
  for f in as_completed(fs):
   try:done.append(f.result())
   except (BudgetStop,Exception) as e:fail.append({"qid":fs[f]["qid"],"error_type":type(e).__name__,"reason":str(e)[:300]})
   if (len(done)+len(fail))%25==0:atomic_json(run/"pipeline_C_status.json",{"phase":"RUNNING","planned":len(pairs),"completed":len(done),"failed":len(fail),"at":now()})
 with (run/"pipeline_C_human_review_queue.jsonl").open("w") as h:
  for x in queue+fail:h.write(json.dumps(x,ensure_ascii=False)+"\n")
 write_csv(run/"pipeline_C_external_verification.csv",[],["qid","status","source_url","checked_at"])
 atomic_json(run/"pipeline_C_status.json",{"phase":"PAUSED" if stop.exists() else "COMPLETED_WITH_FAILURES" if fail else "COMPLETED",
  "planned":len(pairs),"completed":len(done),"failed":len(fail),"all_qa_answer_audit_rows":len(answer),
  "externally_verified":0,"api_outputs_are_not_external_truth":True,"at":now()})
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("run",type=Path);p.add_argument("--workers",type=int,default=32);a=p.parse_args();main(a.run.resolve(),a.workers)

