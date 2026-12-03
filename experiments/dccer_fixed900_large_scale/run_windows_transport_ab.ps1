param(
  [string]$RepoRoot = (Get-Location).Path,
  [string]$Manifest = "runs/20261129_204533_dccer_fixed900_large_scale_execution/transport_diagnostics/representative_requests_v6/sample_manifest.json",
  [string]$OutDir = "",
  [int]$Rounds = 8,
  [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
if ($env:OS -ne "Windows_NT") {
  throw "This wrapper must run on the Windows host that owns 127.0.0.1:7890."
}
if ([string]::IsNullOrWhiteSpace($env:OPENAI_API_KEY)) {
  throw "OPENAI_API_KEY is missing. Set it only in this PowerShell process; it is never printed or written."
}

$env:OPENAI_BASE_URL = "https://api.key77qiqi.xyz/v1"
$env:OPENAI_API_BASE = "https://api.key77qiqi.xyz/v1"
$repo = (Resolve-Path $RepoRoot).Path
$manifestPath = (Resolve-Path (Join-Path $repo $Manifest)).Path
if ([string]::IsNullOrWhiteSpace($OutDir)) {
  $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
  $OutDir = Join-Path $repo "runs/${stamp}_windows_api_path_ab"
} elseif (-not [System.IO.Path]::IsPathRooted($OutDir)) {
  $OutDir = Join-Path $repo $OutDir
}

$script = Join-Path $repo "experiments/dccer_fixed900_large_scale/transport_route_ab.py"
Write-Host "Starting isolated diagnostic. Routes: Windows direct and 127.0.0.1:7890."
Write-Host "The API key will not be printed or stored. Output: $OutDir"
& $Python $script `
  --sample-manifest $manifestPath `
  --out $OutDir `
  --routes "direct,windows7890" `
  --limit 4 `
  --rounds $Rounds
if ($LASTEXITCODE -ne 0) {
  throw "Diagnostic exited with code $LASTEXITCODE"
}
Write-Host "Finished. Return run_manifest.json, summary.json and diagnostic_ledger.sqlite from $OutDir."
