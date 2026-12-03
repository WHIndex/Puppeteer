# HippoRAG2 只读历史检索审计

运行 `bash experiments/hipporag2_retrieval_robustness_audit/run.sh`。自动建立新的Asia/Shanghai时间戳目录；已有目录拒绝覆盖。

仅Python标准库。读取保存的CSV/JSON/JSONL、报告和实际源码AST，不导入HippoRAG/OpenAI/Torch，不加载索引或向量，不重算PPR，不调用任何模型。

输入文件先记录SHA256，报告完成再逐个检查Hash不变。索引二进制只读取其历史manifest，不把元数据核对声称为重新验证全索引内容。

独立测试：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_retrieval_robustness_audit/test_offline.py`。

主表包含Pilot B 44、V12.6原生30、S1原生24、Hayek原生24、Collector14条记录。只选各协议原本的NATIVE基线，不按好坏挑选条件；诊断题、非目标题、PARTIAL和来源限定单列。旧关键种子消融另存，不加入原生样本分母。

`source_manifest.jsonl`提供来源文件及Hash；`reader_evidence.jsonl`保留可见回答；`gold_rank_changes.csv`分解Dense Gold排名与新增文档插入；`seed_comparison.csv`比较保存的归一化reset，缺原始质量不推测。

所有结果为历史条件下的描述性核验。Graph与Dense分数不跨尺度相减，不将相关性或已有内存干预写成新知识更新的因果证据。
