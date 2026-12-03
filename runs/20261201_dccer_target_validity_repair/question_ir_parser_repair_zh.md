# Question→IR Parser修复

修复只读取Question与无support标签的Clean标题/正文：用唯一标题Span替换被疑问前缀、`is from`、`got`、`die`污染的Anchor；对“两个电影导演是否同国”重建`director→country→EQUAL`；对“which award ... got”补全`performer→award_received`。无QID白名单、Gold或Reader输入。

DEV180回归：旧可执行169，新可执行179，新增修复11，结构退化1。但固定300已经被反复观察，因此DEV180只能作为回归集，不能称为完全未见确认。
