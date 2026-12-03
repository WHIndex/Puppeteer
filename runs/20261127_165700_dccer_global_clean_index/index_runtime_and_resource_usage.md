# 运行时与资源

- GPU：2×NVIDIA H100 PCIe，81,559 MiB/卡。
- Embedding：两卡独立Hash分片，NV-Embed-v2，batch=8，segment=2,048，实测GPU利用率97%--100%。
- OpenIE：精确缓存复用21,377篇；缺失375,676篇；SQLite精确请求去重、SSE、gpt-4o-mini、自动HTTP退避。
- OpenIE并发：16个互不重叠分片已运行；切换后首批80次新增尝试为64次HTTP 200、16次在途、0个重复request hash。
- 磁盘：约146 GiB可用，Graph构建前需再次空间门控。
- Reader：0调用。
