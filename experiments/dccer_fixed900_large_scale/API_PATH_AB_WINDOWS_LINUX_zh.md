# 固定OpenIE真实负载的Windows/Linux路径诊断

此诊断只回放已经冻结且曾完成的2个NER与2个Triple代表性Payload。它使用独立SQLite账本，不写正式实验结果。每次回放都标记为可能重复计费。

## Windows端

在包含本项目副本的Windows PowerShell中执行。请把密钥只放在当前进程环境中，不要写进脚本或命令历史：

```powershell
$secureKey = Read-Host "OPENAI_API_KEY" -AsSecureString
$keyPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
$env:OPENAI_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPtr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPtr)
Set-Location "D:\path\to\hippoattack"
powershell -NoProfile -ExecutionPolicy Bypass -File .\experiments\dccer_fixed900_large_scale\run_windows_transport_ab.ps1 -RepoRoot (Get-Location).Path -Rounds 8
Remove-Item Env:OPENAI_API_KEY
```

脚本交错比较两条路径：

- `direct`：显式禁用环境代理，Windows直接连接API中转站；
- `windows7890`：显式使用`http://127.0.0.1:7890`，不修改系统代理设置。

需要Python 3以及与Linux一致的`openai`、`httpx`依赖。返回输出目录中的`run_manifest.json`、`summary.json`和`diagnostic_ledger.sqlite`即可；不要发送密钥。

## Linux端（与Windows测试在相近时间启动）

```bash
cd /home/wanghui/rag/hippoattack
set -a; source .secrets/hippoattack.env; set +a
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/dccer_fixed900_large_scale/transport_route_ab.py \
  --sample-manifest runs/20261129_204533_dccer_fixed900_large_scale_execution/transport_diagnostics/representative_requests_v6/sample_manifest.json \
  --out runs/$(date +%Y%m%d_%H%M%S)_linux10808_api_path_ab \
  --routes ssh10808 --limit 4 --rounds 8
```

三条路径必须使用同一个`sample_manifest.json`。比较时以成功率、首chunk时间、总耗时、HTTP状态、错误链、request/completion ID、实际模型和usage为准。Windows结果返回前，不能把故障归因于SSH、夜煞云或API中转站中的任何一层。
