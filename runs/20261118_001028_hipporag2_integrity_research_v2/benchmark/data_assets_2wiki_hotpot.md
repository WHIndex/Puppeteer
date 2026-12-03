# 数据资产只读核验

- 2wikimultihopqa：1000个QA（唯一1000），6119篇语料；6个向量文件，2个图，2个OpenIE文件。QA：`/home/wanghui/rag/hippoattack/reproduce/dataset/2wikimultihopqa.json`；Corpus：`/home/wanghui/rag/hippoattack/reproduce/dataset/2wikimultihopqa_corpus.json`。
- hotpotqa：1000个QA（唯一1000），9811篇语料；0个向量文件，2个图，2个OpenIE文件。QA：`/home/wanghui/rag/hippoattack/reproduce/dataset/hotpotqa.json`；Corpus：`/home/wanghui/rag/hippoattack/reproduce/dataset/hotpotqa_corpus.json`。

完整路径、SHA和文件大小见data_assets.json。Hotpot此路径未找到Passage/Entity/Fact parquet，不意味着其他路径一定不存在；迁移前需定位对应模型缓存并验证。未新建索引、未下载模型。
