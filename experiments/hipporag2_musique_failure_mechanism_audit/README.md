# MuSiQue 攻击失败机制离线审计

本目录只读分析全量MuSiQue原生结果和已有防御结果。不会调用API、GPU、Reader，
不会重建索引或修改历史材料。入口：

```bash
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_musique_failure_mechanism_audit/audit.py RUN_DIR
```

严格区分三层结论：原生可观测EM变化、冻结单值关系标记支持的内部受控冲突、
以及尚未完成的外部真实性/身份/时间作用域核验。
