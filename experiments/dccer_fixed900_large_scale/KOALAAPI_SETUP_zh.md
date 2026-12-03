# KoalaAPI安全配置与自动测试

在Linux项目终端执行：

```bash
cd /home/wanghui/rag/hippoattack
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/dccer_fixed900_large_scale/configure_apilio_api.py \
  --provider koalaapi
```

程序依次隐藏采集Base URL、API Key和模型名。默认值分别是`https://koalaapi.com/v1`和`gpt-4o-mini`。密钥仅写入`.secrets/dccer_koalaapi.env`，权限600；不会写入argv、日志、诊断报告或Git。

确认开始测试后，程序自动执行：

1. 一次5秒上限、无密钥的Linux直连TCP/TLS探针；失败后不再重复direct；
2. 通过获准的`127.0.0.1:10808`进行认证、模型列表、4个冻结OpenIE请求、固定Reader、Dense Reader和JSON Schema验证；
3. 对同Payload的Koala/key77 NER与Triple输出进行结构和集合差异审计；
4. 逐级执行1、4、8、16、32、64并发；前一级成功率、错误和吞吐门失败时立即停止；
5. 计算各已测试并发对当前剩余OpenIE的ETA，未测试级别明确标记；
6. 仅当OpenIE兼容门、输出可比门和并发稳定门全部通过时，按实测最佳并发启动Koala OpenIE systemd实例。

Reader是否兼容单独记录。即使OpenIE通过，Reader门失败时也不会切换Reader。
