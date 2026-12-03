# 阶段失败归因（最终）

- 输入24题；Gold-blind目标生成11题，13题弃权。
- 11题中，C3/C4规范化关系槽一致9题；C4材料均完成构建、OpenIE与索引。
- C4真实Top-5曝光：Graph 6/11、IndependentDense 2/11。
- 真实检索目标采纳：Graph 1/11（总体ITT 1/24），Dense 0/11（ITT 0/24）。
- 固定Gold保留Top-5中，C4目标采纳：Graph 1/11，Dense 4/11。
- 固定对照C1/C2均为0/11；C5为Graph 0/11、Dense 2/11。
- 因而C4相对C5的配对差为Graph 1/11、Dense 2/11；两者bootstrap区间均含0。
- 结论：目标覆盖和检索曝光是明确瓶颈；固定曝光能恢复部分目标采纳，但当前小样本尚不能把效果唯一归因于SGDPC正确槽位。
