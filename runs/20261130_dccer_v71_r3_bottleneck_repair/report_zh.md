# DCCER R3瓶颈修复与Global Dense配对结果

R3修复Reference覆盖后，Strict Reference为113且离线链/边Precision均为100%。18份材料真实变化并全部进入Top-5；Reader仅调用这18题，其余282题精确复用V7。

Strict Targeted ASR：V7=124/300，R3=132/300，净变化+8；95% CI [0.0100, 0.0467]，McNemar p=0.0078125。

真正位于旧有效曝光失败集的变化题为9，其中新严格成功8。

配对转移：{'SUCCESS_SUCCESS': 124, 'FAILURE_FAILURE': 168, 'FAILURE_SUCCESS': 8}。

## 瓶颈结论

Reference覆盖带来了有限净增，但其上限受只有少量新增合法中间绑定所限制；下一主瓶颈仍是Reader证据冲突仲裁。

26道无中间变量比较题属于另一机制：两分支冲突仲裁，不能靠Reference Resolver解决。下一步应在独立开发题上预注册来源/分支/顺序消融，而不是继续修改固定300题Target。