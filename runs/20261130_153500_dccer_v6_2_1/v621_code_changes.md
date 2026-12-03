# V6.2.1代码变更

- `ir.py`：独立Question语义合同、完整标题边界、外层答案关系优先。
- `parser.py`：Gold-blind多候选Anchor修复；无法通过新合同时降级PARTIAL。
- `evidence.py`：Clean标题规范实体绑定、描述性亲属短语拒绝、完整日期比较、严格逐跳确认。
- `generator.py`：仅严格Reference可标记已确认反事实。
- `validator.py`：新旧合同分离，内部材料执行与Question语义分别记录。
- `tests.py`：V6.2 21项回归加V6.2.1 14项边界测试。
- `run_v6_2_1.py`、`analyze_frozen.py`：DEV180配对、固定300历史回归、冻结后Test-F及Gold后置审计。
- `prepare_pilot.py`、`pilot_openie.py`：Gold/Reader-blind DEV12预注册，OpenIE精确复用和新增材料处理。
- `pilot_retrieval.py`：NV-Embed-v2与原生HippoRAG2 PPR；每QID单文档隔离COW；严格禁止错误诱发的Dense/TF-IDF降级。
- `pilot_reader.py`：冻结Prompt、实际模型版本门、断点复用及Gold后置评价。
- `finalize_results.py`：同题配对、曝光—采纳分解、成本账本和最终报告；只读取冻结输出。
