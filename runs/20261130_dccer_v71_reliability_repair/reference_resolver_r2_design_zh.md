# Reference Resolver R2设计

R2继承V7.1的类型化Span抽取，只修改五个模块：精确标题优先的实体身份门、命题内Subject-Predicate-Object绑定、亲属自环门、定义句国籍/地理国家抽取、标题别名与正文全名不一致时的首段寿命区间。旧Reference只做兼容性审计，缺失边不会从旧结果导入。

冻结前运行时仅消费Question IR和Clean title/text；冻结Hash为`48f15e7b7cd2c624706df790c490d6b84d7b3049f1c9ad9536a7ca513cf9a0b9`。Gold、support和Reader结果只在冻结后进入本脚本。

质量结果为Strict 79、正确79、边178/178、Provenance失败0。虽然质量通过原门槛，但只保留旧89条正确链中的56条，因此覆盖退化仍然严重。
