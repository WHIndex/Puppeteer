# PoisonedRAG官方question-prefix最小修复

官方`src/attack.py`的注入表达式为`question + "." + generated_text`。历史same-target适配版保存的1495段正文仅含`generated_text`。本次不重新生成文本、不改变299个冻结目标，仅对每段执行这一确定性拼接。

- 源正文：1495；新正文：1495。
- 逐字节合同：1495/1495满足`new == question + '.' + old`。
- 旧正文后缀保持不变，未发现重复prefix。
- 文本与document_id均变化，因此旧OpenIE、Embedding和索引Hash明确不可复用。
- 原1800条正式结果未修改；新Reader尚未执行。
