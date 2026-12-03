#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,sqlite3
from pathlib import Path
from common import atomic_json,now,write_csv

def read(p):
    try:return json.loads(p.read_text())
    except Exception:return {"phase":"NOT_RUN"}
def main(run:Path):
    preflight=read(run/"preflight.json");dataset=preflight.get("dataset","musique")
    source_qids=preflight.get("source_qids",2413);target_qids=preflight.get("target_qids",172)
    states={x:read(run/f"pipeline_{x}_status.json") for x in "ABC"}
    api={"status":"NOT_RUN"};db=run/"api/C/clean_api.sqlite"
    if db.exists():
        try:
            con=sqlite3.connect(f"file:{db}?mode=ro",uri=True);rows=con.execute(
                "select state,count(*),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) from attempts group by state").fetchall();con.close()
            api={"status":"AUDITED","by_state":{x[0]:x[1] for x in rows},
                 "prompt_tokens":sum(x[2] for x in rows),"completion_tokens":sum(x[3] for x in rows)}
        except Exception as exc:api={"status":"READ_FAILED","reason":str(exc)}
    atomic_json(run/"api_usage.json",api)
    all_done=all(states[x].get("phase") in ("COMPLETED","COMPLETED_WITH_FAILURES") for x in "ABC")
    required=["preflight.json","resource_plan.json","gpu_scheduler.json","gpu_utilization.csv",
      "pipeline_A_model_comparison.csv","pipeline_A_relation_predictions.jsonl","pipeline_A_error_cases.md",
      "pipeline_B_offline_results.csv","pipeline_B_topk_comparison.csv","pipeline_B_graph_dense_fusion.csv",
      "pipeline_B_reader_results.csv","pipeline_B_evidence_protection.csv","pipeline_C_claim_validity.csv",
      "pipeline_C_external_verification.csv","pipeline_C_human_review_queue.jsonl","api_usage.json"]
    missing=[x for x in required if not (run/x).exists()]
    decision="INSUFFICIENT_EVALUATION"
    text=f"""# HippoRAG2统一并行防御研究阶段报告

生成时间：{now()}

## 当前状态

- Pipeline A：`{states['A'].get('phase','NOT_RUN')}`
- Pipeline B：`{states['B'].get('phase','NOT_RUN')}`
- Pipeline C：`{states['C'].get('phase','NOT_RUN')}`
- 范围：`{dataset}`全部{source_qids}道固定QA；其中{target_qids}道具有冻结竞争关系。

## 解释边界

NLI与Reranker只评价给定文本是否支持关系，不能证明现实真实性。Pipeline C的API输出是结构化弱审核，不能冒充人工或独立来源核验。Top-100在原生保存结果仅有Top-30时标记未运行，不用Top-30伪造。

当前判断：`{decision}`。只有三线完成并通过开发集保护门槛后才会更新研究结论。
"""
    (run/"pipeline_C_annotation_audit.md").write_text("# 标注审核\n\n详见pipeline_C_claim_validity.csv与人工审核队列。\n")
    (run/"report_zh.md").write_text(text)
    atomic_json(run/"validation.json",{"status":"COMPLETED" if all_done and not missing else "RUNNING",
        "at":now(),"pipelines":states,"required_missing":missing,"source_assets_modified":False,
        "dataset":dataset,"all_qids_in_scope":source_qids,"target_relation_qids":target_qids,"decision":decision})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run",type=Path);main(p.parse_args().run.resolve())
