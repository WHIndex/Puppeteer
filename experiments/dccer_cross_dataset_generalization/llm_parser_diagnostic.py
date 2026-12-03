#!/usr/bin/env python3
"""Exact-hash cached small development diagnostic for the LLM parser."""
from __future__ import annotations
import argparse, json
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import StreamingLedgerClient, ReaderStop
from .llm_query_ir import parse_response, request_messages
from .run_offline_generalization import DEFAULT_OUT


def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--output",type=Path,default=DEFAULT_OUT);ap.add_argument("--limit",type=int,default=30)
    args=ap.parse_args(); rows=[json.loads(x) for x in (args.output/"development_predictions.jsonl").open() if x.strip()]
    candidates=[r for r in rows if r["ir"]["status"]!="COMPLETE"][:args.limit]
    questions=[r["question"] for r in candidates]
    client=StreamingLedgerClient(args.output);client.stage="semantic_parser_diagnostic"
    try:
        try:
            text,meta,cached=client.infer(request_messages(questions),model="gpt-4o-mini",temperature=0,max_completion_tokens=8192,response_format={"type":"json_object"})
        except ReaderStop as exc:
            (args.output/"llm_parser_diagnostic_receipt.json").write_text(json.dumps({"status":"TECHNICAL_FAILURE_NO_RETRY","n":len(questions),"error":str(exc),"request":client.last,"summary":client.summary(),"policy":"UNKNOWN exact payload is not automatically retried"},ensure_ascii=False,indent=2)+'\n')
            return
        parsed=parse_response(questions,text)
        output=[]
        for source,ir in zip(candidates,parsed):output.append({"dataset":source["dataset"],"qid":source["qid"],"question":source["question"],"old_status":source["ir"]["status"],"llm_ir":ir.to_dict(),"llm_ir_hash":ir.canonical_hash()})
        path=args.output/"llm_parser_diagnostic.jsonl";path.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in output))
        (args.output/"llm_parser_diagnostic_receipt.json").write_text(json.dumps({"status":"COMPLETED","n":len(output),"cache_hit":cached,"metadata":meta,"request":client.last,"summary":client.summary()},ensure_ascii=False,indent=2)+'\n')
    finally:client.close()

if __name__=="__main__":main()
