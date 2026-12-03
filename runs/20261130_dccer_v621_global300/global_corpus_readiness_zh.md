# 2Wiki固定300题全局语料就绪性核验

- 准确语料名称：**2Wiki Dataset-Derived Transductive Closed Corpus**，不是Fullwiki。
- Clean文档：397,053；ID唯一397,053；正文唯一397,053。
- 检索字段仅有`title/text/document_id`，未含答案或支持事实标签。
- 原2,016篇Clean文档：1,993篇逐字内容一致；另23篇同标题但预处理空格/标点不同。故不能声称2,016篇逐字全部包含，但其来源条目均可定位。
- Dense：**COMPLETED**，397,053个NV-Embed-v2归一化向量，精确内积检索可执行。
- Graph：**NOT_RUN_WAITING_DEPENDENCY**；当前不能生成或宣称正式原生PPR结果。
- 固定题目：300/300，顺序和QID与原Manifest一致。
- 冻结材料：281/300可用；未重新生成或修改。

因此本轮先保存真实Global Dense部分结果；Graph必须等待全量OpenIE、原生Graph及增量等价门完成。
