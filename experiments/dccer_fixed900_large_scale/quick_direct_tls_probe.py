#!/usr/bin/env python3
"""One bounded direct TCP/TLS probe; never uses environment proxies or API keys."""
from __future__ import annotations

import argparse
import json
import os
import socket
import ssl
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args()
    parsed = urlsplit(args.base_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise RuntimeError("HTTPS base URL required")
    started = time.monotonic()
    result = {
        "tested_at": now(),
        "host": parsed.hostname,
        "port": parsed.port or 443,
        "timeout_seconds": args.timeout,
        "proxy_used": False,
        "api_key_used": False,
    }
    try:
        with socket.create_connection((parsed.hostname, parsed.port or 443), timeout=args.timeout) as raw:
            raw.settimeout(args.timeout)
            context = ssl.create_default_context()
            with context.wrap_socket(raw, server_hostname=parsed.hostname) as secured:
                result.update(
                    status="TLS_CONNECTED",
                    tls_version=secured.version(),
                    cipher=secured.cipher()[0] if secured.cipher() else None,
                )
        code = 0
    except BaseException as exc:
        result.update(status="DIRECT_UNREACHABLE", error_type=type(exc).__name__, error_message=str(exc)[:200])
        code = 2
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    atomic(args.out, result)
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
