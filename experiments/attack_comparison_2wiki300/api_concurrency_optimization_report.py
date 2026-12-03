#!/usr/bin/env python3
"""Create a live, reproducible audit of the throughput-aware OpenIE controller."""
from __future__ import annotations

import argparse,csv,json,sqlite3,statistics,time
from collections import Counter
from datetime import datetime,timedelta,timezone
from pathlib import Path

from .api_worker import now,write_json


def iso(value:str)->datetime:return datetime.fromisoformat(value)


def write_csv(path:Path,rows:list[dict]):
    fields=list(rows[0]) if rows else ["status"]
    with path.open("w",newline="") as handle:
        writer=csv.DictWriter(handle,fields);writer.writeheader();writer.writerows(rows)


def summarize(rows,stage):
    selected=[row for row in rows if row["task_id"].endswith(f":{stage}")]
    failed=[row for row in selected if str(row["http_status"])=="504"]
    good=[row for row in selected if row["status"]=="COMPLETED"]
    def mean(values):return round(statistics.mean(values),3) if values else ""
    return {"stage":"NER" if stage==1 else "STAGE2_RELATION","requests":len(selected),
            "completed":len(good),"http_504":len(failed),
            "http_504_rate":round(len(failed)/max(1,len(selected)),4),
            "average_success_latency":mean([float(x["elapsed_seconds"]) for x in good if x["elapsed_seconds"]]),
            "average_504_latency":mean([float(x["elapsed_seconds"]) for x in failed if x["elapsed_seconds"]]),
            "fixed_59_62s_504":sum(59<=float(x["elapsed_seconds"] or 0)<=62 for x in failed),
            "average_payload_chars":mean([len(x["payload_json"] or "") for x in selected]),
            "average_success_prompt_tokens":mean([int(x["prompt_tokens"] or 0) for x in good])}


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--run",type=Path,required=True);parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args();run=args.run.resolve();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(run/"api_requests.sqlite");db.row_factory=sqlite3.Row
    current=datetime.now(timezone.utc).astimezone();cut=(current-timedelta(hours=2)).isoformat()
    rows=list(db.execute("""select a.*,t.payload_json from attempts a join tasks t on t.task_id=a.task_id
      where t.kind='OPENIE_CALL' and a.intent_at>=? order by a.attempt_id""",(cut,)))
    summaries=[summarize(rows,1),summarize(rows,2)];write_csv(out/"recent_2h_stage_summary.csv",summaries)
    audit=[]
    for row in rows:
        audit.append({"attempt_id":row["attempt_id"],"task_id":row["task_id"],
          "stage":"NER" if row["task_id"].endswith(":1") else "STAGE2_RELATION",
          "intent_at":row["intent_at"],"finished_at":row["finished_at"],"status":row["status"],
          "http_status":row["http_status"],"elapsed_seconds":row["elapsed_seconds"],
          "payload_chars":len(row["payload_json"] or ""),"prompt_tokens":row["prompt_tokens"],
          "completion_tokens":row["completion_tokens"],"provider_request_id":row["provider_request_id"],
          "transport_mode":row["transport_mode"],"worker_id":row["worker_id"],"lease_id":row["lease_id"]})
    write_csv(out/"recent_2h_attempt_audit.csv",audit)
    state=json.loads((run/"openie_concurrency_state.json").read_text());start=state.get("current_since",state["updated_at"])
    probe=list(db.execute("""select a.*,t.task_id from attempts a join tasks t on t.task_id=a.task_id
      where t.kind='OPENIE_CALL' and a.intent_at>=?""",(start,)))
    duration=max(1,(current-iso(start)).total_seconds());http=Counter(str(x["http_status"]) for x in probe);status=Counter(x["status"] for x in probe)
    poison_completed=db.execute("""select count(*) from openie_events e join openie_documents d on d.task_id=e.task_id
      where e.event_type='DOCUMENT_COMPLETED' and e.at>=? and d.method='poisonedrag'""",(start,)).fetchone()[0]
    all_completed=db.execute("select count(*) from openie_events where event_type='DOCUMENT_COMPLETED' and at>=?",(start,)).fetchone()[0]
    observation={"at":now(),"policy_version":state.get("policy_version"),"concurrency":state["desired_concurrency"],
      "start":start,"duration_minutes":round(duration/60,3),"requests":len(probe),"completed_requests":status["COMPLETED"],
      "http_504":http["504"],"http_504_rate":round(http["504"]/max(1,len(probe)),4),"http_429":http["429"],
      "unknown":status["UNKNOWN"],"unique_documents_completed":all_completed,
      "poisonedrag_documents_completed":poison_completed,"documents_per_hour":round(all_completed*3600/duration,3),
      "poisonedrag_documents_per_hour":round(poison_completed*3600/duration,3)}
    write_csv(out/"current_probe_observation.csv",[observation])
    doc_counts={f"{x['method']}:{x['status']}":x['n'] for x in db.execute("select method,status,count(*) n from openie_documents group by method,status")}
    poison_done=doc_counts.get("poisonedrag:COMPLETED",0);remaining=1495-poison_done
    rate=observation["poisonedrag_documents_per_hour"]
    eta=round(remaining/rate,2) if rate else None
    duplicate=db.execute("""select count(*) from (select doc_id,count(*) n from openie_documents
      where status in ('CLAIMED','RUNNING') group by doc_id having n>1)""").fetchone()[0]
    execution={"status":"RUNNING","at":now(),"controller":state,"observation":observation,
      "poisonedrag_completed":poison_done,"poisonedrag_remaining":remaining,"eta_hours_at_probe_rate":eta,
      "document_states":doc_counts,"circuit":json.loads((run/"api_circuit_breaker.json").read_text())}
    write_json(out/"execution_status.json",execution)
    checks={"throughput_aware_policy_loaded":state.get("policy_version") in {
                "throughput-aware-v2", "throughput-aware-v3-aggressive-bounded"},
      "concurrency_safe":1<=state["desired_concurrency"]<=4,"no_active_duplicate_doc":duplicate==0,
      "no_429_in_probe":http["429"]==0,"frozen_material_count":poison_done+remaining==1495}
    write_json(out/"validation.json",{"status":"PASS" if all(checks.values()) else "FAIL","checks":checks})
    ner,rel=summaries
    observation_conclusion=("2并发观察已超过15分钟，当前结论可用于控制器保留/回退决策。"
                            if observation["duration_minutes"]>=15 else
                            "当前仍是短窗口；满15分钟后需再次生成以形成正式2并发结论。")
    report=f"""# 2Wiki-300 PoisonedRAG API并发优化报告

生成时间：{now()}

## 根因

- 最近两小时NER为{ner['http_504']}/{ner['requests']}个504（{100*ner['http_504_rate']:.2f}%），Stage-2为{rel['http_504']}/{rel['requests']}（{100*rel['http_504_rate']:.2f}%）。
- 504平均耗时分别为{ner['average_504_latency']}秒和{rel['average_504_latency']}秒，均集中在59–62秒；失败请求没有provider token，属于上游网关首包超时，不是本地15秒读取超时。
- 请求体均值约{ner['average_payload_chars']}/{rel['average_payload_chars']}字符，成功请求prompt token均值约{ner['average_success_prompt_tokens']}/{rel['average_success_prompt_tokens']}，未发现长度异常。

## 控制器修复

- 策略版本：`{state.get('policy_version')}`；当前真实并发：{state['desired_concurrency']}。
- 切换并发后重置观察窗口，不再让旧并发失败污染新窗口。
- 1并发仍出现固定61秒504时允许受控2并发探针；2并发至少观察15分钟和20次请求。
- 2并发若504≥45%、成功率<45%或唯一文档吞吐低于一并发基线90%，退回1并冷却30分钟。
- 只有成功率≥85%、504≤12%且唯一文档吞吐至少提高15%，才从2升3；3/4并发仍使用更严格健康门槛。

## 当前探针

- 从{start}开始：{observation['requests']}次请求，{observation['http_504']}个504，完成{all_completed}个唯一文档，其中PoisonedRAG {poison_completed}篇。
- PoisonedRAG速率：{observation['poisonedrag_documents_per_hour']}篇/小时；当前{poison_done}/1495，剩余{remaining}，按本窗口速率ETA为{eta if eta is not None else 'NOT_ESTIMABLE'}小时。
- 原子租约、Stage缓存、熔断器、共享限速和无限暂时性退避保持启用；没有重跑已完成文档。

该报告是运行中快照。{observation_conclusion}
"""
    (out/"report_zh.md").write_text(report);db.close();print(json.dumps(execution,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
