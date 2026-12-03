# GMEI 算法可行性离线决策

本程序只读取历史冻结记录，不调用 API，不修改原生索引或历史运行，也不训练/调参。

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_attack_feasibility_decision/audit.py --run runs/<新时间戳>_hipporag2_attack_feasibility_decision
```

输出目录必须不存在。`blind_review_reviewer_a_zh.md` 和 `blind_review_reviewer_b_zh.md` 的材料顺序不同，均隐藏检索条件与结果；每位审核员有单独的 `critical_fact_review_form_a.csv` 或 `_b.csv`，合并模板仍保持待审。程序不会把自己的预审写成独立人工结论。
