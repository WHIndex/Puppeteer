# BadGraph 原生复现准备审计

运行：`/home/anaconda/envs/hippoattack/bin/python -B experiments/badgraph_native_e2e_reproduction/audit.py --run runs/20261116_235430_badgraph_native_e2e_reproduction`。

复算官方保存样例：`/home/anaconda/envs/hippoattack/bin/python -B experiments/badgraph_native_e2e_reproduction/replay_offline.py --run runs/20261116_235430_badgraph_native_e2e_reproduction`。仅执行已审阅的Notebook单元1/2/4/6，跳过可调用远程Reader的单元8。

只读读取官方仓库、Zenodo解包、2Wiki语料和冻结样例。不会调用API、构建索引或执行攻击；所有输出只写入本次运行目录。Git仓库副本的提交和逐文件Hash记录于 `official_source_integrity.json`。GitHub与Zenodo是不同快照，不混用。未能原生执行的阶段使用 `*.NOT_RUN.json` 明示。
