#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,os,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"runs/20261127_163039_dccer_corpus_and_dependency_recovery"


def write(path,text):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
def jwrite(path,value):write(path,json.dumps(value,ensure_ascii=False,indent=2)+"\n")


def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 manifest=json.loads((SOURCE/"clean_corpus_rebuild_manifest.json").read_text())
 write(out/"gpu_environment_diagnosis.md","""# GPU环境诊断

状态：`HOST_GPU_AVAILABLE_SANDBOX_DEVICE_MAPPING_ABSENT`。

受限执行沙箱内没有`/dev/nvidia*`，所以`nvidia-smi`、NVML和`torch.cuda.is_available()`失败；宿主机检查显示两张NVIDIA H100 PCIe、Driver 570.124.06正常，PyTorch 2.5.1+cu124识别2卡，小型CUDA矩阵乘法通过。无需卸载驱动或重启机器。持久化GPU服务必须在宿主用户systemd环境运行。
""")
 write(out/"global_corpus_provenance.md",f"""# 全局Clean语料来源合同

- 协议：`Dataset-Derived Transductive Closed Corpus`。
- 来源：原始2Wiki train.jsonl全部167,454行所附context；包含历史DEV、TEST及其他行的上下文。
- 文档数：{manifest['unique_documents']:,}；context实例：{manifest['context_instances']:,}。
- 构建时只读取`context.title/context.sentences`，不读取answer、evidences、supporting_facts。
- 运行时Gold访问：否；按TEST200结果逐题补文档：否；攻击文档：否。
- Corpus SHA256：`{manifest['corpus_sha256']}`。

因此这是传导式数据集闭集，不应表述为inductive或开放Web攻击设置。
""")
 for name,title in [("openie_cache_reuse_report.md","OpenIE缓存复用"),("embedding_cache_reuse_report.md","Embedding缓存复用"),("index_runtime_and_resource_usage.md","运行时与资源"),("reader_readiness_decision.md","Reader就绪决定"),("report_zh.md","DCCER全局Clean索引阶段报告")]:
  write(out/name,f"# {title}\n\n状态：`RUNNING`。以`openie_processing_progress.json`和各manifest为实时依据。Reader保持NOT_RUN。\n")
 pending={"status":"RUNNING","corpus_sha256":manifest["corpus_sha256"],"documents":manifest["unique_documents"],"created_at":time.strftime("%FT%T%z")}
 for name in ["global_embedding_manifest.json","global_graph_index_manifest.json","global_dense_index_manifest.json","global_index_validation.json"]:jwrite(out/name,{**pending,"status":"NOT_RUN_WAITING_DEPENDENCY"})
 for name in ["graph_dense_retrieval_results.csv","goldfact_recall_at5_at10.csv","dependency_recovery_on_global_index.csv","retrieval_failure_analysis.csv"]:write(out/name,"status,reason\nNOT_RUN,GLOBAL_INDEX_NOT_COMPLETE\n")
 jwrite(out/"validation.json",{**pending,"status":"RUNNING","openie":"PREPARING_CACHE_AUDIT","embedding":"READY_TO_START","graph":"NOT_RUN","dense":"NOT_RUN","retrieval":"NOT_RUN","reader":"NOT_RUN"})
 write(out/"reproduction_commands.md",f"""# 复现命令

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.prepare --out {out}
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.embed_chunks --out {out} --shard-index 0 --num-shards 2 --batch-size 8
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.embed_chunks --out {out} --shard-index 1 --num-shards 2 --batch-size 8
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.pipeline --out {out} --workers 4
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.downstream --out {out}
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_global_clean_index.post_index --out {out}
```
""")
 print(out)


if __name__=="__main__":main()
