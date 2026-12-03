# DCCER V7.1 Resolver设计

V7.1候选只替换Reference Resolver，不修改Target、V7材料模板、Dense索引、Prompt或评价器。

## 新旧差异

- 新Resolver消费单独净化的`Question + IR + Clean title/text`文件，运行路径不含Gold、support标签、官方分解或Reader结果。
- 实体关系从类型化触发Span内匹配完整Clean标题，保留缩写、重音、连字符和括号别名；多个标题/对象时拒绝。
- 每条接受边保存title、原始context序号、正文SHA256、精确字符偏移和原文Span；原始数据无Document ID时明确记为无原生ID。
- 国籍只接受身份/国籍结构；不把居住地、工作地、作品国家和任意国家提及当作国籍。
- 日期只接受显式born/died日期或紧邻标题的合理寿命区间；不接受作品年份和任职区间。
- 只有所有IR Atom均有类型正确、方向正确、Provenance完整的Span才输出Strict Reference。

## 实际结果与停止条件

冻结候选在读取Gold前产生75条Strict Reference。事后规则辅助审计得到边级182/186（97.85%）、完整链71/75（94.67%）、实体绑定73/75（97.33%）。预设门槛为边级≥98%、链级≥95%、Provenance缺失0、全部负例通过、旧6条错误链全部拒绝或纠正。后3项通过，但前2项未通过，因此状态为`BLOCKED_BY_REFERENCE_QUALITY_GATE`。

本轮没有根据4个固定300题误接受重新修改Resolver，也没有生成V7.1材料或调用Reader。
