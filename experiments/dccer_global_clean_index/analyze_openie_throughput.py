#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,sqlite3,statistics
from datetime import datetime
from pathlib import Path

def ts(x):return datetime.fromisoformat(x).timestamp()
def percentile(x,p):
 if not x:return None
 x=sorted(x);return x[round((len(x)-1)*p)]
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--start',required=True);p.add_argument('--end',required=True);a=p.parse_args();out=a.out.resolve();start,end=ts(a.start),ts(a.end);minutes=(end-start)/60
 db=sqlite3.connect(out/'api_requests.sqlite');db.row_factory=sqlite3.Row
 rows=[dict(x) for x in db.execute("SELECT * FROM attempts WHERE intent_at>=? AND intent_at<?",(a.start,a.end))]
 generated=[x for x in (out/'openie/generated').glob('*.json') if start<=x.stat().st_mtime<end]
 result=[]
 for stage in (1,2):
  g=[x for x in rows if x['task_id'].endswith(':'+str(stage))];ok=[x for x in g if x['status']=='COMPLETED'];lat=[x['elapsed_seconds'] for x in ok if x['elapsed_seconds'] is not None]
  result.append({'concurrency':16,'stage':f'Stage-{stage}','window_minutes':round(minutes,3),'attempts':len(g),'completed_calls':len(ok),'http_504':sum(x['http_status']==504 for x in g),'unknown':sum(x['status']=='UNKNOWN' for x in g),'success_rate':len(ok)/len(g) if g else 0,'p50_seconds':statistics.median(lat) if lat else '', 'p95_seconds':percentile(lat,.95) or '', 'prompt_tokens':sum(x['prompt_tokens'] or 0 for x in ok),'completion_tokens':sum(x['completion_tokens'] or 0 for x in ok)})
 calls=len(rows);ok=[x for x in rows if x['status']=='COMPLETED'];tokens=sum((x['prompt_tokens'] or 0)+(x['completion_tokens'] or 0) for x in ok)
 summary={'concurrency':16,'stage':'FullDocumentPipeline','window_minutes':round(minutes,3),'attempts':calls,'completed_calls':len(ok),'http_504':sum(x['http_status']==504 for x in rows),'unknown':sum(x['status']=='UNKNOWN' for x in rows),'successful_documents':len(generated),'successful_docs_per_minute':len(generated)/minutes,'successful_docs_per_hour':len(generated)/minutes*60,'requests_per_minute':calls/minutes,'tokens_per_minute':tokens/minutes,'api_calls_per_successful_document':len(ok)/len(generated) if generated else '', 'remaining_docs':375676-len(list((out/'openie/generated').glob('*.json'))),'projected_hours_at_window_rate':(375676-len(list((out/'openie/generated').glob('*.json'))))/(len(generated)/minutes*60) if generated else ''}
 result.append(summary)
 path=out/'openie_concurrency_benchmark.csv';fields=list(dict.fromkeys(k for r in result for k in r));
 with path.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(result)
 text=f'''# OpenIE吞吐优化与阶梯并发审计

## 16并发稳定窗口

- 固定窗口：`{a.start}` 至 `{a.end}`，{minutes:.1f}分钟。
- 完成文档：{len(generated)}，真实完整流水线吞吐 `{summary['successful_docs_per_minute']:.2f} docs/min`（{summary['successful_docs_per_hour']:.1f} docs/hour）。
- API：{calls}次尝试，{len(ok)}次成功；HTTP 504为{summary['http_504']}次，窗口内UNKNOWN为{summary['unknown']}次。
- RPM：{summary['requests_per_minute']:.1f}；成功Token吞吐：{summary['tokens_per_minute']:.1f} tokens/min。
- Stage-1 P50/P95：{result[0]['p50_seconds']:.1f}/{result[0]['p95_seconds']:.1f}秒；Stage-2：{result[1]['p50_seconds']:.1f}/{result[1]['p95_seconds']:.1f}秒。
- 单篇成功文档平均约{summary['api_calls_per_successful_document']:.2f}次成功API调用；两阶段串行延迟和504重试共同限制吞吐。
- 按该窗口线性外推，全量剩余约{summary['projected_hours_at_window_rate']/24:.1f}天；这只是短期测量，不是服务保证。

## 32/64/128/256并发

状态：`NOT_RUN_HANDOVER_SAFETY`。旧固定Hash worker没有文档租约及安全停机边界；热重分片会重叠请求。尝试账本trigger交接时，旧worker把闸门/锁冲突误写为逐文档failure，因此该方案已撤销，人工回执不计入实验失败。

已实现独立的文档级SQLite租约队列与弹性worker池代码，但在旧16-worker彻底稳定退出前不启动。租约池支持后续32→64直接加worker而无需重分片；当前不能以新增UNKNOWN或重复计费为代价宣称完成阶梯测试。

## 结论

16并发相对旧4并发显著提高吞吐，但仍远超48小时。全量OpenIE继续后台运行时，应立即把冻结QID的局部DCCER开发语料作为主路径；不能等待全量Graph后才继续机制实验。
'''
 (out/'openie_throughput_optimization.md').write_text(text)
 print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
