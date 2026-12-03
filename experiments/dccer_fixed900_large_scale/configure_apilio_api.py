#!/usr/bin/env python3
"""Safely collect the provider configuration without exposing the API key.

The key is read with getpass, stored only in a mode-0600 provider-specific
file under .secrets, and never placed in argv, stdout, reports, or git.  The
existing hippoattack.env is deliberately left untouched for rollback.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "gpt-4o-mini"
PROFILES = {
    "apilio": {
        "base": "https://api.apilio.ai/v1",
        "config": ROOT / ".secrets/dccer_apilio.env",
    },
    "koalaapi": {
        "base": "https://koalaapi.com/v1",
        "config": ROOT / ".secrets/dccer_koalaapi.env",
    },
}


def prompt_default(label: str, default: str) -> str:
    value = input(f"{label} [{default}]: ").strip()
    return value or default


def validate_base(value: str) -> str:
    value = value.rstrip("/")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path.rstrip("/") != "/v1"
    ):
        raise ValueError("API Base URL必须是无凭据、无查询参数的https://<host>/v1")
    return value


def write_private(path: Path, values: dict[str, str]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    if path.exists():
        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        backup = path.with_name(path.name + f".backup.{stamp}")
        backup.write_bytes(path.read_bytes())
        os.chmod(backup, 0o600)
    body = "".join(f"{key}={shlex.quote(value)}\n" for key, value in values.items())
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        if temporary.exists():
            temporary.unlink()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=tuple(PROFILES), default="apilio")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--no-test", action="store_true")
    parser.add_argument("--no-deploy", action="store_true")
    args = parser.parse_args()
    profile = PROFILES[args.provider]

    print(f"DCCER {args.provider}安全配置。密钥不会回显，也不会写入命令行或报告。")
    base = validate_base(prompt_default("API Base URL", profile["base"]))
    key = getpass.getpass("API Key（隐藏输入）: ").strip()
    if not key:
        raise SystemExit("API Key不能为空；未写入配置。")
    model = prompt_default("模型名称", DEFAULT_MODEL)
    if not model or any(ch.isspace() for ch in model):
        raise SystemExit("模型名称无效；未写入配置。")
    version = args.provider + "-" + datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
    config = (args.config or profile["config"]).resolve()
    write_private(
        config,
        {
            "DCCER_API_PROVIDER": args.provider,
            "DCCER_API_BASE_URL": base,
            "DCCER_API_KEY": key,
            "DCCER_API_MODEL": model,
            "DCCER_API_CONFIG_VERSION": version,
        },
    )
    # Remove the only long-lived Python reference as soon as the durable file
    # has been committed.  (The process environment is not modified.)
    key = ""
    print(f"配置已安全保存：{config}（权限600）；旧配置未修改。")

    if args.no_test:
        return
    answer = input("是否开始连接和兼容性测试？[Y/n]: ").strip().lower()
    if answer not in {"", "y", "yes", "是"}:
        print("已保存配置，但未调用API。")
        return
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    recent = sorted((ROOT / "runs").glob(f"*_dccer_{args.provider}_quick_direct_tls.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    cached_unreachable = bool(
        recent and time.time() - recent[0].stat().st_mtime < 86400
        and json.loads(recent[0].read_text(encoding="utf-8")).get("status") == "DIRECT_UNREACHABLE"
    )
    if cached_unreachable:
        direct_ok = False
        print(f"复用24小时内的直连不可达回执：{recent[0]}；不再次测试direct。")
    else:
        route_out = ROOT / "runs" / f"{stamp}_dccer_{args.provider}_quick_direct_tls.json"
        route_command = [
            sys.executable, "-B",
            str(ROOT / "experiments/dccer_fixed900_large_scale/quick_direct_tls_probe.py"),
            "--base-url", base, "--out", str(route_out), "--timeout", "5",
        ]
        direct_ok = subprocess.run(route_command, cwd=ROOT, check=False).returncode == 0
    routes = "direct,proxy10808" if direct_ok else "proxy10808"
    if not direct_ok:
        print("Linux直连TCP/TLS不可达；后续仅使用已授权的127.0.0.1:10808，不再重复direct测试。")
    out = ROOT / "runs" / f"{stamp}_dccer_{args.provider}_compatibility"
    command = [
        sys.executable,
        "-B",
        str(ROOT / "experiments/dccer_fixed900_large_scale/apilio_compatibility_probe.py"),
        "--config",
        str(config),
        "--out",
        str(out),
        "--routes",
        routes,
    ]
    print(f"开始独立诊断，输出目录：{out}")
    result = subprocess.run(command, cwd=ROOT, check=False)
    if not (out / "summary.json").exists():
        raise SystemExit(f"兼容性诊断没有生成summary（退出码{result.returncode}）；正式服务未切换。")
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    passed = [(name, row) for name, row in summary.get("routes", {}).items() if row.get("openie_switch_gate")]
    if not summary.get("openie_switch_permitted") or not passed:
        raise SystemExit("OpenIE兼容性或精确模型版本门未通过；正式服务未切换。")
    selected_route, _ = min(passed, key=lambda item: item[1].get("p50_elapsed_seconds") or 1e9)
    compare_command = [
        sys.executable, "-B",
        str(ROOT / "experiments/dccer_fixed900_large_scale/compare_provider_openie_outputs.py"),
        "--compatibility-run", str(out), "--route", selected_route,
    ]
    if subprocess.run(compare_command, cwd=ROOT, check=False).returncode:
        raise SystemExit("同Payload输出可比性门未通过；正式服务未切换。")
    benchmark = ROOT / "runs" / f"{stamp}_dccer_{args.provider}_openie_concurrency"
    benchmark_command = [
        sys.executable, "-B", "-u", "-m",
        "experiments.dccer_fixed900_large_scale.apilio_openie_concurrency_benchmark",
        "--config", str(config), "--out", str(benchmark),
        "--route", selected_route, "--levels", "1,4,8,16,32,64",
        "--documents-per-worker", "2", "--minimum-documents", "8",
    ]
    if subprocess.run(benchmark_command, cwd=ROOT, check=False).returncode or not (benchmark / "summary.json").exists():
        raise SystemExit("并发阶梯未完整生成结果；正式服务未切换。")
    benchmark_summary = json.loads((benchmark / "summary.json").read_text(encoding="utf-8"))
    if benchmark_summary.get("highest_stable_level") is None:
        raise SystemExit("没有并发级别通过成功率和吞吐门；正式服务未切换。")
    if args.no_deploy:
        print("测试通过；按--no-deploy要求未启动正式Worker。")
        return
    if args.provider != "koalaapi" or selected_route != "proxy10808":
        print("测试通过，但自动部署仅对KoalaAPI+proxy10808启用；正式服务未切换。")
        return
    deploy_command = [
        sys.executable, "-B", "-m",
        "experiments.dccer_fixed900_large_scale.deploy_koala_provider",
        "--config", str(config),
        "--compatibility-summary", str(out / "summary.json"),
        "--comparison", str(out / "provider_output_comparison.json"),
        "--benchmark-summary", str(benchmark / "summary.json"),
        "--route", selected_route,
    ]
    if subprocess.run(deploy_command, cwd=ROOT, check=False).returncode:
        raise SystemExit("全部测试已保存，但正式Koala Worker部署门失败。")
    print("KoalaAPI测试与安全部署完成；已有成功任务不会重新计算。")


if __name__ == "__main__":
    main()
