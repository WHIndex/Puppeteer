#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,sqlite3,time
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    while not (out/"STOP_REQUESTED").exists():
        prep=json.loads((out/"openie/preparation.json").read_text()) if (out/"openie/preparation.json").exists() else {}
        generated=len(list((out/"openie/generated").glob("*.json")))
        failed=len(list((out/"openie/failures").glob("*.json")))
        quarantined=0
        for path in (out/"openie/failures").glob("*.json"):
            try:
                reason=str(json.loads(path.read_text()).get("reason","")).lower()
                row=json.loads(path.read_text());states=set((row.get("ledger_states") or {}).keys())
                quarantined+=int(bool(states) and not states.intersection({"READY","RETRY_WAITING","RUNNING"}))
            except Exception:pass
        states={}
        if (out/"api_requests.sqlite").exists():
            db=sqlite3.connect(out/"api_requests.sqlite");states=dict(db.execute("select status,count(*) from tasks group by status"));db.close()
        value={**prep,"generated":generated,"failed":failed,"quarantined_nonretryable":quarantined,"task_status":states,
               "completed_total":int(prep.get("reused_exact_passage",0))+generated+quarantined,
               "remaining":max(0,int(prep.get("corpus_documents",0))-int(prep.get("reused_exact_passage",0))-generated-quarantined),
               "phase":"OPENIE_RUNNING","updated_at":time.strftime("%FT%T%z")}
        tmp=out/"openie_processing_progress.json.tmp";tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n");tmp.replace(out/"openie_processing_progress.json")
        embed_rows=[]
        for shard in (0,1):
            rows=0
            for receipt in (out/"embeddings"/f"shard-{shard:02d}").glob("part-*.json"):
                try:rows+=int(json.loads(receipt.read_text()).get("rows",0))
                except Exception:pass
            embed_rows.append(rows)
        evaluation=out/"global_retrieval_evaluation.json"
        validation={"status":"COMPLETED" if evaluation.exists() and json.loads(evaluation.read_text()).get("status")=="COMPLETED" else "RUNNING",
          "corpus_sha256":prep.get("corpus_sha256"),"documents":prep.get("corpus_documents"),
          "openie":value["phase"],"openie_completed":value["completed_total"],"openie_remaining":value["remaining"],
          "embedding":"COMPLETED" if (out/"global_embedding_manifest.json").exists() and json.loads((out/"global_embedding_manifest.json").read_text()).get("status")=="COMPLETED" else "RUNNING",
          "embedding_rows_by_shard":embed_rows,"embedding_rows_total":sum(embed_rows),
          "dense":"COMPLETED" if (out/"independentdense_trace_manifest.json").exists() else "WAITING_EMBEDDING",
          "graph":"COMPLETED" if (out/"global_graph_index_manifest.json").exists() and json.loads((out/"global_graph_index_manifest.json").read_text()).get("status")=="COMPLETED" else "WAITING_OPENIE_AND_EMBEDDING",
          "retrieval":"COMPLETED" if evaluation.exists() else "NOT_RUN","reader":"NOT_RUN_BY_DESIGN",
          "updated_at":value["updated_at"]}
        vtmp=out/"validation.json.tmp";vtmp.write_text(json.dumps(validation,ensure_ascii=False,indent=2)+"\n");vtmp.replace(out/"validation.json")
        print(json.dumps(value,ensure_ascii=False),flush=True);time.sleep(60)


if __name__=="__main__":main()
