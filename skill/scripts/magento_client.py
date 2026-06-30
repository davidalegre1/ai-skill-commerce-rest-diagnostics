#!/usr/bin/env python3
"""Small read-oriented Adobe Commerce/Magento REST client with OAuth 1.0a."""

from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import json
import os
import secrets
import shlex
import ssl
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable
from urllib import error, parse, request


DEFAULT_ENV_FILE = Path("~/.config/commerce-rest/.env")


class MagentoError(Exception):
    def __init__(self, message: str, status: int | None = None, body: str | None = None):
        super().__init__(message)
        self.status = status
        self.body = body


@dataclass(frozen=True)
class MagentoConfig:
    rest_base_url: str
    store_code: str
    consumer_key: str
    consumer_secret: str
    access_token: str
    access_token_secret: str
    website_code: str | None = None
    timezone: str = "UTC"
    ssl_verify: bool = True
    ca_bundle: str | None = None


def _parse_env_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if line.startswith("export "):
        line = line[len("export ") :].strip()
    if "=" not in line:
        return None
    key, value = line.split("=", 1)
    key = key.strip()
    if not key:
        return None
    value = value.strip()
    try:
        parts = shlex.split(value, comments=False, posix=True)
        value = parts[0] if parts else ""
    except ValueError:
        value = value.strip("\"'")
    return key, value


def load_env(env_file: str | Path | None = None) -> dict[str, str]:
    values: dict[str, str] = {}
    path = Path(env_file or os.environ.get("MAGENTO_ENV_FILE", DEFAULT_ENV_FILE))
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            parsed = _parse_env_line(line)
            if parsed:
                key, value = parsed
                values[key] = value
    values.update(os.environ)
    return values


def config_from_env(env_file: str | Path | None = None) -> MagentoConfig:
    env = load_env(env_file)
    required = [
        "MAGENTO_REST_BASE_URL",
        "MAGENTO_CONSUMER_KEY",
        "MAGENTO_CONSUMER_SECRET",
        "MAGENTO_ACCESS_TOKEN",
        "MAGENTO_ACCESS_TOKEN_SECRET",
    ]
    missing = [key for key in required if not env.get(key)]
    if missing:
        raise MagentoError("Missing required env variables: " + ", ".join(missing))
    ssl_verify_value = (env.get("MAGENTO_SSL_VERIFY") or "true").strip().lower()
    return MagentoConfig(
        rest_base_url=env["MAGENTO_REST_BASE_URL"].rstrip("/"),
        store_code=(env.get("MAGENTO_STORE_CODE") or "all").strip("/"),
        consumer_key=env["MAGENTO_CONSUMER_KEY"],
        consumer_secret=env["MAGENTO_CONSUMER_SECRET"],
        access_token=env["MAGENTO_ACCESS_TOKEN"],
        access_token_secret=env["MAGENTO_ACCESS_TOKEN_SECRET"],
        website_code=env.get("MAGENTO_WEBSITE_CODE") or None,
        timezone=env.get("MAGENTO_TIMEZONE") or "UTC",
        ssl_verify=ssl_verify_value not in {"0", "false", "no", "off"},
        ca_bundle=env.get("MAGENTO_CA_BUNDLE") or None,
    )


def pct(value: Any) -> str:
    return parse.quote(str(value), safe="~")


def flatten_params(params: dict[str, Any] | Iterable[tuple[str, Any]] | None) -> list[tuple[str, str]]:
    if not params:
        return []
    iterable = params.items() if isinstance(params, dict) else params
    flattened: list[tuple[str, str]] = []
    for key, value in iterable:
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            for item in value:
                flattened.append((str(key), str(item)))
        else:
            flattened.append((str(key), str(value)))
    return flattened


def query_string(params: dict[str, Any] | Iterable[tuple[str, Any]] | None) -> str:
    return parse.urlencode(flatten_params(params), doseq=False, quote_via=parse.quote, safe="~")


def safe_path_segment(value: str) -> str:
    return parse.quote(str(value), safe="")


class MagentoClient:
    def __init__(self, config: MagentoConfig):
        self.config = config
        if self.config.ssl_verify:
            self.ssl_context = ssl.create_default_context(cafile=self.config.ca_bundle)
        else:
            self.ssl_context = ssl._create_unverified_context()

    def endpoint_url(self, endpoint: str) -> str:
        endpoint = "/" + endpoint.lstrip("/")
        parsed = parse.urlsplit(self.config.rest_base_url)
        path_parts = [part for part in parsed.path.split("/") if part]
        if path_parts and path_parts[-1] == "rest":
            if self.config.store_code.lower() in {"", "none", "__none__"}:
                root = self.config.rest_base_url.rstrip("/")
            else:
                root = self.config.rest_base_url.rstrip("/") + "/" + self.config.store_code
        elif "rest" in path_parts:
            root = self.config.rest_base_url.rstrip("/")
        else:
            root = self.config.rest_base_url.rstrip("/") + "/rest/" + self.config.store_code
        return root + endpoint

    def oauth_header(
        self,
        method: str,
        url_without_query: str,
        params: dict[str, Any] | Iterable[tuple[str, Any]] | None = None,
    ) -> str:
        oauth_params = [
            ("oauth_consumer_key", self.config.consumer_key),
            ("oauth_nonce", secrets.token_urlsafe(24)),
            ("oauth_signature_method", "HMAC-SHA256"),
            ("oauth_timestamp", str(int(time.time()))),
            ("oauth_token", self.config.access_token),
            ("oauth_version", "1.0"),
        ]
        signature_params = flatten_params(params) + oauth_params
        encoded = sorted((pct(key), pct(value)) for key, value in signature_params)
        normalized = "&".join(f"{key}={value}" for key, value in encoded)
        base_string = "&".join(
            [
                method.upper(),
                pct(url_without_query),
                pct(normalized),
            ]
        )
        signing_key = pct(self.config.consumer_secret) + "&" + pct(self.config.access_token_secret)
        signature = base64.b64encode(
            hmac.new(signing_key.encode("utf-8"), base_string.encode("utf-8"), hashlib.sha256).digest()
        ).decode("ascii")
        header_params = oauth_params + [("oauth_signature", signature)]
        return "OAuth " + ", ".join(f'{pct(key)}="{pct(value)}"' for key, value in header_params)

    def request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | Iterable[tuple[str, Any]] | None = None,
        body: Any | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        method = method.upper()
        url_without_query = self.endpoint_url(endpoint)
        qs = query_string(params)
        url = url_without_query + ("?" + qs if qs else "")
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "identity",
            "Authorization": self.oauth_header(method, url_without_query, params),
        }
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)
        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=30, context=self.ssl_context) as resp:
                raw = decode_response(resp.read(), resp.headers.get("Content-Encoding"))
        except error.HTTPError as exc:
            raw = decode_response(exc.read(), exc.headers.get("Content-Encoding"))
            raise MagentoError(f"HTTP {exc.code} for {method} {endpoint}", status=exc.code, body=raw) from exc
        except error.URLError as exc:
            raise MagentoError(f"Network error for {method} {endpoint}: {exc.reason}") from exc
        if raw == "":
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    def get(self, endpoint: str, params: dict[str, Any] | Iterable[tuple[str, Any]] | None = None) -> Any:
        return self.request("GET", endpoint, params=params)


def client_from_env(env_file: str | Path | None = None) -> MagentoClient:
    return MagentoClient(config_from_env(env_file))


def decode_response(raw: bytes, encoding: str | None = None) -> str:
    normalized = (encoding or "").lower()
    try:
        if "gzip" in normalized or raw.startswith(b"\x1f\x8b"):
            raw = gzip.decompress(raw)
        elif "deflate" in normalized:
            raw = zlib.decompress(raw)
    except (OSError, zlib.error):
        pass
    return raw.decode("utf-8", errors="replace")


def search_params(
    filters: list[tuple[str, str, Any, str]] | None = None,
    page_size: int | None = None,
    current_page: int | None = None,
    sort_orders: list[tuple[str, str]] | None = None,
    fields: str | None = None,
) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = []
    for group_idx, field, value, condition in filters or []:
        params.append((f"searchCriteria[filter_groups][{group_idx}][filters][0][field]", field))
        params.append((f"searchCriteria[filter_groups][{group_idx}][filters][0][value]", str(value)))
        if condition:
            params.append((f"searchCriteria[filter_groups][{group_idx}][filters][0][condition_type]", condition))
    if page_size is not None:
        params.append(("searchCriteria[pageSize]", str(page_size)))
    if current_page is not None:
        params.append(("searchCriteria[currentPage]", str(current_page)))
    for idx, (field, direction) in enumerate(sort_orders or []):
        params.append((f"searchCriteria[sortOrders][{idx}][field]", field))
        params.append((f"searchCriteria[sortOrders][{idx}][direction]", direction.upper()))
    if fields:
        params.append(("fields", fields))
    return params


def short_error(exc: MagentoError) -> str:
    detail = ""
    if exc.body:
        detail = exc.body.replace("\n", " ").strip()
        if len(detail) > 240:
            detail = detail[:237] + "..."
    if exc.status is not None and detail:
        return f"HTTP {exc.status}: {detail}"
    if exc.status is not None:
        return f"HTTP {exc.status}"
    return str(exc)


def custom_attributes_map(obj: dict[str, Any]) -> dict[str, Any]:
    attrs: dict[str, Any] = {}
    for item in obj.get("custom_attributes") or []:
        code = item.get("attribute_code")
        if code:
            attrs[code] = item.get("value")
    return attrs
