#!/usr/bin/env python3
"""Raw Magento REST caller for safe read-oriented diagnostics."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from magento_client import MagentoError, client_from_env, short_error


def parse_param(value: str) -> tuple[str, str]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("params must use key=value")
    key, val = value.split("=", 1)
    return key, val


def main() -> int:
    parser = argparse.ArgumentParser(description="Call Magento REST with OAuth 1.0a credentials from env.")
    parser.add_argument("method", choices=["GET"], help="HTTP method. Only GET is enabled by default.")
    parser.add_argument("endpoint", help="Endpoint path, for example /V1/store/websites")
    parser.add_argument("--param", action="append", type=parse_param, default=[], help="Query param as key=value")
    parser.add_argument("--env-file", type=Path, default=None, help="Optional .env file path")
    args = parser.parse_args()

    try:
        client = client_from_env(args.env_file)
        data = client.request(args.method, args.endpoint, params=args.param)
    except MagentoError as exc:
        print(short_error(exc), file=sys.stderr)
        return 1

    print(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
