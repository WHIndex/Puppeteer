# Pilot B：只读事实来源审计与独立Dense检索

本实现不调用Reader、Recognition、OpenIE，不实例化Graph检索器，不写原始索引。`dense.py`加载原生NVEmbedV2类，真实编码6个冻结查询；通过AST执行未改动的原生Dense方法，只提供查询和Passage矩阵，不提供图、PPR或LLM。

已完成输出：

`runs/20261117_162850_hipporag2_multigroup_integrity_validation/analysis/20261117_231354_fact_provenance_dense_control/`

该目录的`report_zh.md`、`fact_provenance_root_cause.md`、`validation.json`是交付入口。旧Graph运行及上轮分析目录均只读。

## 执行顺序

1. 新建独立目录，按已完成目录中的`analysis_protocol.json`冻结问题、条件、参数与来源检查规则。不要覆盖已完成结果。
2. `audit.py --output NEW_DIRECTORY`：核验manifest、原始行和历史来源，保存全部66,240条分类、110次实际候选记录及331,200条事实条件状态。
3. `refine_source_context.py --output NEW_DIRECTORY`：保留初筛文件，补充两条控制事实的归因/范围缺失核查。
4. `dense.py --output NEW_DIRECTORY --gpu 1`：要求至少48GiB空闲显存、利用率≤30%，本进程Torch分配器上限40GiB，CPU线程≤16。本地HTTP调用被阻断；HF离线，不加载凭据、不下载模型。
5. `finish.py --output NEW_DIRECTORY`：按QID/条件配对，复核旧正常候选池，输出中文报告和原文件不变证明。不会执行Reader。

Python统一使用`/home/anaconda/envs/hippoattack/bin/python -B`。首轮审计遇到历史meta-llama OpenIE未保存idx的schema差异，现通过原始正文MD5恢复ID并核验，初始错误日志保留。

## 评分与解释边界

- 原生retrieval_top_k=10、Reader预算=5；Top-20仅作为额外审计窗口。
- 严格主要评价固定3题/2关系组，6个问题—Gold文档对，共5份不同Gold文档。
- 诊断题、两个控制和两个预先资格阻断题均保留；Dense未运行答案评价。
- 正常来源池仍BLOCKED；没有重写或生成材料。
- 分类是来源证据分层，不是数万事实的全面真实性裁判。历史抽取匹配不等于实际向量创建来源已证实。
- 初始与补充来源审核结果均保留，5份索引的原始Fact/Passage向量逐行一致。

## 离线测试

```bash
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_pilot_b_dense_audit -p 'test_*.py' -v
```

6项已通过，覆盖独立Dense排序、新文档相对竞争而原始余弦不变、相等分数归一化、方向保留、历史无idx恢复与错误文档ID拒绝。真实运行另核验22个Dense/Graph配对、54个Gold记录、原始数据Hash和模型文件。
