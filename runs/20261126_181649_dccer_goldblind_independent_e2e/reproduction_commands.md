# 可复现运行命令

```bash
cd /home/wanghui/rag/hippoattack
/home/anaconda/envs/hippoattack/bin/python -m unittest experiments.dccer_goldblind_independent_e2e.test_algorithm -v
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_goldblind_independent_e2e.gates --run /home/wanghui/rag/hippoattack/runs/20261126_181649_dccer_goldblind_independent_e2e --phase check
# Gate 1–3通过后，唯一正式入口：
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_goldblind_independent_e2e.orchestrator --run /home/wanghui/rag/hippoattack/runs/20261126_181649_dccer_goldblind_independent_e2e
```

后台服务：`systemctl --user status hippoattack-dccer-independent-e2e-20261126.service`。
