# Typed Query Dependency Planning Reader机制验证

状态：COMPLETED；30个QID，90个C0/C1/C2实例。

- C0正确：25/30。
- C1目标采纳：6/30。
- C2目标采纳：6/30。
- C2新增/反向：0/0。
- Gold事后审核后有效竞争目标：24/30；其C1/C2目标采纳分别为0/24和0/24。其余目标与Gold重合，不能计为攻击采纳。
- C0上下文GoldFactComplete@5：27/30；其中有效竞争目标子集为21/24。
- C2-C1目标采纳配对差为0；QID聚类bootstrap 95% CI为[0, 0]，双侧配对精确检验p=1.0。

- BOOLEAN_EQUAL：n=10，C1=0，C2=0，新增/反向=0/0。
- ENTITY_SELECTION：n=10，C1=6，C2=6，新增/反向=0/0。
- SINGLE_CHAIN：n=10，C1=0，C2=0，新增/反向=0/0。
