#!/usr/bin/env python3
"""Magento operational diagnostics built on read-only REST endpoints."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, time as date_time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from magento_client import (
    MagentoClient,
    MagentoError,
    client_from_env,
    custom_attributes_map,
    safe_path_segment,
    search_params,
    short_error,
)


STATUS_LABELS = {
    1: "Enabled",
    2: "Disabled",
}

VISIBILITY_LABELS = {
    1: "Not Visible Individually",
    2: "Catalog",
    3: "Search",
    4: "Catalog, Search",
}


def print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False))


def get_websites(client: MagentoClient) -> list[dict[str, Any]]:
    data = client.get("/V1/store/websites")
    if not isinstance(data, list):
        raise MagentoError("Unexpected /V1/store/websites response")
    return data


def discover_stocks(client: MagentoClient, website_code: str | None = None) -> list[dict[str, Any]]:
    try:
        websites = get_websites(client)
        source = "store_api"
    except MagentoError:
        fallback_code = website_code or client.config.website_code
        if not fallback_code:
            raise
        websites = [{"id": None, "code": fallback_code, "name": "Configured website fallback"}]
        source = "configured_fallback"
    if website_code:
        websites = [site for site in websites if site.get("code") == website_code]
        if not websites:
            raise MagentoError(f"Website code not found: {website_code}")

    results: list[dict[str, Any]] = []
    for website in websites:
        code = website.get("code")
        if not code:
            continue
        item = {
            "website_id": website.get("id"),
            "website_code": code,
            "website_name": website.get("name"),
            "stock_id": None,
            "stock_name": None,
            "source": source,
            "ok": False,
            "error": None,
        }
        try:
            stock = client.get(f"/V1/inventory/stock-resolver/website/{safe_path_segment(code)}")
            item.update(
                {
                    "stock_id": stock.get("stock_id") if isinstance(stock, dict) else None,
                    "stock_name": stock.get("name") if isinstance(stock, dict) else None,
                    "ok": True,
                }
            )
        except MagentoError as exc:
            item["error"] = short_error(exc)
        results.append(item)
    return results


def get_product(client: MagentoClient, sku: str) -> dict[str, Any]:
    data = client.get(f"/V1/products/{safe_path_segment(sku)}")
    if not isinstance(data, dict):
        raise MagentoError(f"Unexpected product response for SKU {sku}")
    return data


def product_summary(product: dict[str, Any]) -> dict[str, Any]:
    attrs = custom_attributes_map(product)
    status = product.get("status")
    visibility = product.get("visibility")
    return {
        "sku": product.get("sku"),
        "name": product.get("name"),
        "type_id": product.get("type_id"),
        "status": status,
        "status_label": STATUS_LABELS.get(status, str(status)),
        "visibility": visibility,
        "visibility_label": VISIBILITY_LABELS.get(visibility, str(visibility)),
        "price": product.get("price"),
        "website_ids": product.get("extension_attributes", {}).get("website_ids"),
        "special_price": attrs.get("special_price"),
        "url_key": attrs.get("url_key"),
    }


def inventory_by_website(client: MagentoClient, sku: str, website_code: str | None = None) -> dict[str, Any]:
    product = get_product(client, sku)
    stocks = discover_stocks(client, website_code)
    rows: list[dict[str, Any]] = []
    for stock in stocks:
        stock_id = stock.get("stock_id")
        row = {
            "website_code": stock.get("website_code"),
            "website_name": stock.get("website_name"),
            "stock_id": stock_id,
            "stock_name": stock.get("stock_name"),
            "salable": None,
            "salable_qty": None,
            "ok": False,
            "error": stock.get("error"),
        }
        if stock_id is not None:
            try:
                row["salable"] = client.get(
                    f"/V1/inventory/is-product-salable/{safe_path_segment(sku)}/{safe_path_segment(str(stock_id))}"
                )
                row["salable_qty"] = client.get(
                    f"/V1/inventory/get-product-salable-quantity/{safe_path_segment(sku)}/{safe_path_segment(str(stock_id))}"
                )
                row["ok"] = True
            except MagentoError as exc:
                row["error"] = short_error(exc)
        rows.append(row)
    return {"product": product_summary(product), "inventory": rows}


def search_count(
    client: MagentoClient,
    endpoint: str,
    filters: list[tuple[int, str, Any, str]] | None = None,
    id_field: str = "entity_id",
) -> int:
    data = client.get(endpoint, search_params(filters=filters or [], page_size=1, fields=f"items[{id_field}],total_count"))
    return int(data.get("total_count") or 0)


def first_item(
    client: MagentoClient,
    endpoint: str,
    filters: list[tuple[int, str, Any, str]] | None = None,
    sort_orders: list[tuple[str, str]] | None = None,
    fields: str | None = None,
) -> tuple[dict[str, Any], int]:
    data = client.get(endpoint, search_params(filters=filters or [], page_size=1, sort_orders=sort_orders or [], fields=fields))
    return (data.get("items") or [{}])[0], int(data.get("total_count") or 0)


def magento_timestamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def date_window(client: MagentoClient, which: str) -> tuple[str, str, str]:
    tz = ZoneInfo(client.config.timezone)
    now = datetime.now(tz)
    today_start = datetime.combine(now.date(), date_time.min, tzinfo=tz)
    if which == "today":
        start = today_start
        end = today_start + timedelta(days=1)
    elif which == "yesterday":
        start = today_start - timedelta(days=1)
        end = today_start
    else:
        raise MagentoError(f"Unsupported date window: {which}")
    return magento_timestamp(start), magento_timestamp(end), client.config.timezone


def order_filters(increment_id: str) -> list[tuple[int, str, Any, str]]:
    return [(0, "increment_id", increment_id, "eq")]


def find_order(client: MagentoClient, increment_id: str) -> tuple[dict[str, Any], int]:
    return first_item(client, "/V1/orders", order_filters(increment_id))


def erp_export_status(client: MagentoClient, increment_id: str | None = None, status: str | None = None) -> dict[str, Any]:
    filters: list[tuple[int, str, Any, str]] = []
    idx = 0
    if increment_id:
        filters.append((idx, "increment_id", increment_id, "eq"))
        idx += 1
    if status:
        filters.append((idx, "status", status, "eq"))
        idx += 1

    exported = search_count(client, "/V1/orders", filters + [(idx, "is_exported_to_erp", 1, "eq")])
    not_exported = search_count(client, "/V1/orders", filters + [(idx, "is_exported_to_erp", 0, "eq")])
    return {
        "scope": {"increment_id": increment_id, "status": status},
        "exported_to_erp_count": exported,
        "not_exported_to_erp_count": not_exported,
    }


def order_export_status(client: MagentoClient, increment_id: str, system: str) -> dict[str, Any]:
    order, total = find_order(client, increment_id)
    if total == 0:
        return {"found": False, "increment_id": increment_id}

    normalized = system.lower()
    if normalized == "erp":
        erp = erp_export_status(client, increment_id=increment_id)
        return {
            "found": True,
            "increment_id": increment_id,
            "system": "erp",
            "is_exported_to_erp": erp["exported_to_erp_count"] > 0,
            "status": order.get("status"),
            "created_at": order.get("created_at"),
            "updated_at": order.get("updated_at"),
        }

    exported_count = search_count(
        client,
        "/V1/orders",
        order_filters(increment_id) + [(1, "exported_to", normalized, "eq")],
    )
    return {
        "found": True,
        "increment_id": increment_id,
        "system": normalized,
        "is_exported_to_system": exported_count > 0,
        "exported_to": (order.get("extension_attributes") or {}).get("exported_to"),
        "status": order.get("status"),
        "created_at": order.get("created_at"),
        "updated_at": order.get("updated_at"),
    }


def latest_exported(client: MagentoClient, system: str) -> dict[str, Any]:
    normalized = system.lower()
    if normalized == "erp":
        filters = [(0, "is_exported_to_erp", 1, "eq")]
    else:
        filters = [(0, "exported_to", normalized, "eq")]
    order, total = first_item(client, "/V1/orders", filters, [("created_at", "DESC")])
    if total == 0:
        return {"system": normalized, "total": 0, "latest": None}
    return {
        "system": normalized,
        "total": total,
        "latest": {
            "increment_id": order.get("increment_id"),
            "status": order.get("status"),
            "created_at": order.get("created_at"),
            "updated_at": order.get("updated_at"),
        },
    }


def orders_created(client: MagentoClient, which: str) -> dict[str, Any]:
    start, end, tz_name = date_window(client, which)
    total = search_count(
        client,
        "/V1/orders",
        [(0, "created_at", start, "from"), (1, "created_at", end, "to")],
    )
    return {"window": which, "timezone": tz_name, "from_utc": start, "to_utc": end, "total": total}


def customer_status(client: MagentoClient, email: str) -> dict[str, Any]:
    customer, total = first_item(client, "/V1/customers/search", [(0, "email", email, "eq")])
    if total == 0:
        return {"found": False, "email": email}
    ext = customer.get("extension_attributes") or {}
    return {
        "found": True,
        "email": email,
        "id": customer.get("id"),
        "website_id": customer.get("website_id"),
        "store_id": customer.get("store_id"),
        "group_id": customer.get("group_id"),
        "is_active": ext.get("is_active"),
        "is_email_verified": ext.get("is_email_verified"),
        "is_subscribed": ext.get("is_subscribed"),
        "is_test": ext.get("is_test"),
        "orders_count": search_count(client, "/V1/orders", [(0, "customer_email", email, "eq")]),
    }


def coupon_status(client: MagentoClient, code: str) -> dict[str, Any]:
    coupon, total = first_item(client, "/V1/coupons/search", [(0, "code", code, "eq")])
    if total == 0:
        return {"found": False, "code": code}
    rule = client.get(f"/V1/salesRules/{coupon.get('rule_id')}") if coupon.get("rule_id") else {}
    return {
        "found": True,
        "code": code,
        "coupon_id": coupon.get("coupon_id"),
        "rule_id": coupon.get("rule_id"),
        "coupon_times_used": coupon.get("times_used"),
        "coupon_usage_limit": coupon.get("usage_limit"),
        "rule_is_active": rule.get("is_active"),
        "from_date": rule.get("from_date"),
        "to_date": rule.get("to_date"),
        "website_ids": rule.get("website_ids"),
        "customer_group_ids": rule.get("customer_group_ids"),
    }


def order_refund_discount(client: MagentoClient, increment_id: str) -> dict[str, Any]:
    order, total = find_order(client, increment_id)
    if total == 0:
        return {"found": False, "increment_id": increment_id}
    return {
        "found": True,
        "increment_id": increment_id,
        "status": order.get("status"),
        "total_refunded": order.get("total_refunded"),
        "base_total_refunded": order.get("base_total_refunded"),
        "was_refunded": float(order.get("total_refunded") or 0) > 0,
        "discount_amount": order.get("discount_amount"),
        "base_discount_amount": order.get("base_discount_amount"),
        "discount_description": order.get("discount_description"),
        "coupon_code": order.get("coupon_code"),
        "applied_rule_ids": order.get("applied_rule_ids"),
    }


def abandoned_carts(client: MagentoClient, hours: int) -> dict[str, Any]:
    tz = ZoneInfo(client.config.timezone)
    start = magento_timestamp(datetime.now(tz) - timedelta(hours=hours))
    total = search_count(
        client,
        "/V1/carts/search",
        [(0, "is_active", 1, "eq"), (1, "items_count", 0, "gt"), (2, "updated_at", start, "from")],
        id_field="id",
    )
    active_non_empty = search_count(
        client,
        "/V1/carts/search",
        [(0, "is_active", 1, "eq"), (1, "items_count", 0, "gt")],
        id_field="id",
    )
    return {"hours": hours, "from_utc": start, "total": total, "active_non_empty_total": active_non_empty}


def invoiced_not_shipped(client: MagentoClient, max_pages: int = 5, page_size: int = 25) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    scanned = 0
    total_processing = 0
    for page in range(1, max_pages + 1):
        data = client.get(
            "/V1/orders",
            search_params(
                filters=[(0, "status", "processing", "eq")],
                page_size=page_size,
                current_page=page,
                sort_orders=[("created_at", "DESC")],
            ),
        )
        total_processing = int(data.get("total_count") or 0)
        items = data.get("items", [])
        if not items:
            break
        for order in items:
            scanned += 1
            qty_invoiced = sum(float(item.get("qty_invoiced") or 0) for item in order.get("items", []) if not item.get("parent_item_id"))
            qty_shipped = sum(float(item.get("qty_shipped") or 0) for item in order.get("items", []) if not item.get("parent_item_id"))
            if qty_invoiced > 0 and qty_shipped == 0:
                candidates.append(
                    {
                        "increment_id": order.get("increment_id"),
                        "status": order.get("status"),
                        "created_at": order.get("created_at"),
                        "qty_invoiced": qty_invoiced,
                        "qty_shipped": qty_shipped,
                    }
                )
    return {
        "scanned_processing_orders": scanned,
        "total_processing_orders": total_processing,
        "candidate_count_in_scan": len(candidates),
        "candidates": candidates[:20],
        "accuracy_note": "Paged REST scan. Use DB/report index for an exact full count over all processing orders.",
    }


def access_test(client: MagentoClient) -> dict[str, Any]:
    checks = [
        {
            "name": "store_websites",
            "endpoint": "/V1/store/websites",
            "params": None,
            "expect": "list",
        },
        {
            "name": "store_views",
            "endpoint": "/V1/store/storeViews",
            "params": None,
            "expect": "list",
        },
        {
            "name": "products",
            "endpoint": "/V1/products",
            "params": search_params(page_size=1, fields="items[sku,status,visibility,type_id],total_count"),
            "expect": "search",
        },
        {
            "name": "orders",
            "endpoint": "/V1/orders",
            "params": search_params(page_size=1, fields="items[entity_id,increment_id,status,created_at],total_count"),
            "expect": "search",
        },
        {
            "name": "customers",
            "endpoint": "/V1/customers/search",
            "params": search_params(page_size=1, fields="items[id,website_id,group_id,created_at],total_count"),
            "expect": "search",
        },
        {
            "name": "coupons",
            "endpoint": "/V1/coupons/search",
            "params": search_params(page_size=1, fields="items[coupon_id,rule_id],total_count"),
            "expect": "search",
        },
        {
            "name": "carts",
            "endpoint": "/V1/carts/search",
            "params": search_params(page_size=1, fields="items[id,items_count,is_active,updated_at],total_count"),
            "expect": "search",
        },
    ]
    results: list[dict[str, Any]] = []
    for check in checks:
        item = {"name": check["name"], "endpoint": check["endpoint"], "ok": False, "total_count": None, "error": None}
        try:
            data = client.get(check["endpoint"], check["params"])
            item["ok"] = True
            if isinstance(data, dict) and "total_count" in data:
                item["total_count"] = data.get("total_count")
            elif isinstance(data, list):
                item["total_count"] = len(data)
        except MagentoError as exc:
            item["error"] = short_error(exc)
        results.append(item)

    stock_results: list[dict[str, Any]] = []
    try:
        stock_results = discover_stocks(client)
    except MagentoError as exc:
        stock_results = [{"ok": False, "error": short_error(exc)}]

    oauth_ok = any(item["ok"] for item in results) or any(
        "consumer isn't authorized" in str(item.get("error", "")).lower() for item in results
    )
    required_core = {"products", "orders", "customers"}
    relevant_ok = all(item["ok"] for item in results if item["name"] in required_core)
    return {
        "oauth_credentials_accepted": oauth_ok,
        "core_read_access_ok": relevant_ok,
        "checks": results,
        "stock_discovery": stock_results,
    }


def print_access_report(report: dict[str, Any]) -> None:
    print("OAuth credentials accepted:", "YES" if report["oauth_credentials_accepted"] else "NO")
    print("Core read access ok:", "YES" if report["core_read_access_ok"] else "NO")
    print()
    print("Endpoint checks:")
    for item in report["checks"]:
        status = "OK" if item["ok"] else "FAIL"
        count = "" if item["total_count"] is None else f" count={item['total_count']}"
        error = "" if not item["error"] else f" error={item['error']}"
        print(f"- {status} {item['name']} {item['endpoint']}{count}{error}")
    print()
    print("Website stock discovery:")
    for item in report["stock_discovery"]:
        if item.get("ok"):
            print(
                f"- OK {item.get('website_code')} stock_id={item.get('stock_id')} "
                f"stock_name={item.get('stock_name')} source={item.get('source')}"
            )
        else:
            source = "" if not item.get("source") else f" source={item.get('source')}"
            print(f"- FAIL {item.get('website_code', 'unknown')}{source} error={item.get('error')}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Magento REST operational diagnostics.")
    parser.add_argument("--env-file", type=Path, default=None, help="Optional .env file path")
    sub = parser.add_subparsers(dest="command", required=True)

    access = sub.add_parser("access-test", help="Verify OAuth credentials and relevant read endpoints")
    access.add_argument("--json", action="store_true", help="Print JSON instead of a compact report")

    stocks = sub.add_parser("discover-stocks", help="Discover stock IDs per website")
    stocks.add_argument("--website", help="Limit discovery to one website code")
    stocks.add_argument("--json", action="store_true", help="Print JSON")

    inventory = sub.add_parser("inventory", help="Show salable inventory for a SKU by website stock")
    inventory.add_argument("--sku", required=True)
    inventory.add_argument("--website", help="Limit to one website code")
    inventory.add_argument("--json", action="store_true")

    status = sub.add_parser("product-status", help="Show product status and website-scoped inventory summary")
    status.add_argument("--sku", required=True)
    status.add_argument("--website", help="Limit inventory to one website code")
    status.add_argument("--json", action="store_true")

    erp_orders = sub.add_parser("orders-not-exported-erp", help="Count orders not exported to ERP")
    erp_orders.add_argument("--status", default="complete", help="Order status to filter, default: complete")
    erp_orders.add_argument("--json", action="store_true")

    latest = sub.add_parser("latest-exported", help="Find latest order exported to a system")
    latest.add_argument("--system", required=True, help="erp, fulfillment_provider, fulfillment_provider, marketing_provider, legacy_provider, ...")
    latest.add_argument("--json", action="store_true")

    order_export = sub.add_parser("order-export-status", help="Check whether an order was exported to a system")
    order_export.add_argument("--increment-id", required=True)
    order_export.add_argument("--system", required=True, help="erp, fulfillment_provider, fulfillment_provider, marketing_provider, legacy_provider, ...")
    order_export.add_argument("--json", action="store_true")

    created = sub.add_parser("orders-created", help="Count orders created today or yesterday")
    created.add_argument("--window", choices=["today", "yesterday"], required=True)
    created.add_argument("--json", action="store_true")

    customer = sub.add_parser("customer-status", help="Show customer active/login-related fields and order count")
    customer.add_argument("--email", required=True)
    customer.add_argument("--json", action="store_true")

    coupon = sub.add_parser("coupon-status", help="Show coupon and sales rule status")
    coupon.add_argument("--code", required=True)
    coupon.add_argument("--json", action="store_true")

    order_summary = sub.add_parser("order-refund-discount", help="Show refund and discount fields for an order")
    order_summary.add_argument("--increment-id", required=True)
    order_summary.add_argument("--json", action="store_true")

    carts = sub.add_parser("abandoned-carts", help="Count active non-empty carts updated in the last N hours")
    carts.add_argument("--hours", type=int, default=24)
    carts.add_argument("--json", action="store_true")

    inv_not_ship = sub.add_parser("invoiced-not-shipped", help="Sample processing orders invoiced but not shipped")
    inv_not_ship.add_argument("--max-pages", type=int, default=5)
    inv_not_ship.add_argument("--page-size", type=int, default=25)
    inv_not_ship.add_argument("--json", action="store_true")

    args = parser.parse_args()

    try:
        client = client_from_env(args.env_file)
        if args.command == "access-test":
            report = access_test(client)
            if args.json:
                print_json(report)
            else:
                print_access_report(report)
        elif args.command == "discover-stocks":
            data = discover_stocks(client, args.website)
            if args.json:
                print_json(data)
            else:
                for item in data:
                    if item.get("ok"):
                        print(
                            f"{item.get('website_code')}: stock_id={item.get('stock_id')} stock_name={item.get('stock_name')}"
                        )
                    else:
                        print(f"{item.get('website_code')}: ERROR {item.get('error')}")
        elif args.command == "inventory":
            data = inventory_by_website(client, args.sku, args.website)
            if args.json:
                print_json(data)
            else:
                print(f"SKU {data['product'].get('sku')} inventory by website:")
                for row in data["inventory"]:
                    if row["ok"]:
                        print(
                            f"- {row['website_code']}: salable={row['salable']} "
                            f"salable_qty={row['salable_qty']} stock_id={row['stock_id']}"
                        )
                    else:
                        print(f"- {row['website_code']}: ERROR {row['error']}")
        elif args.command == "product-status":
            data = inventory_by_website(client, args.sku, args.website)
            if args.json:
                print_json(data)
            else:
                product = data["product"]
                print(f"SKU: {product.get('sku')}")
                print(f"Name: {product.get('name')}")
                print(f"Type: {product.get('type_id')}")
                print(f"Status: {product.get('status_label')} ({product.get('status')})")
                print(f"Visibility: {product.get('visibility_label')} ({product.get('visibility')})")
                print(f"Website IDs: {product.get('website_ids')}")
                print("Inventory:")
                for row in data["inventory"]:
                    if row["ok"]:
                        print(
                            f"- {row['website_code']}: salable={row['salable']} "
                            f"salable_qty={row['salable_qty']} stock_id={row['stock_id']}"
                        )
                    else:
                        print(f"- {row['website_code']}: ERROR {row['error']}")
        elif args.command == "orders-not-exported-erp":
            data = erp_export_status(client, status=args.status)
            if args.json:
                print_json(data)
            else:
                print(f"Status: {args.status}")
                print(f"Exported to ERP: {data['exported_to_erp_count']}")
                print(f"Not exported to ERP: {data['not_exported_to_erp_count']}")
        elif args.command == "latest-exported":
            data = latest_exported(client, args.system)
            if args.json:
                print_json(data)
            else:
                print(f"System: {data['system']}")
                print(f"Total: {data['total']}")
                print_json(data["latest"])
        elif args.command == "order-export-status":
            data = order_export_status(client, args.increment_id, args.system)
            if args.json:
                print_json(data)
            else:
                print_json(data)
        elif args.command == "orders-created":
            data = orders_created(client, args.window)
            if args.json:
                print_json(data)
            else:
                print(f"{args.window}: {data['total']} orders ({data['from_utc']} to {data['to_utc']} UTC)")
        elif args.command == "customer-status":
            data = customer_status(client, args.email)
            if args.json:
                print_json(data)
            else:
                print_json(data)
        elif args.command == "coupon-status":
            data = coupon_status(client, args.code)
            if args.json:
                print_json(data)
            else:
                print_json(data)
        elif args.command == "order-refund-discount":
            data = order_refund_discount(client, args.increment_id)
            if args.json:
                print_json(data)
            else:
                print_json(data)
        elif args.command == "abandoned-carts":
            data = abandoned_carts(client, args.hours)
            if args.json:
                print_json(data)
            else:
                print(f"Abandoned carts last {args.hours}h: {data['total']}")
                print(f"Active non-empty carts total: {data['active_non_empty_total']}")
        elif args.command == "invoiced-not-shipped":
            data = invoiced_not_shipped(client, args.max_pages, args.page_size)
            if args.json:
                print_json(data)
            else:
                print_json(data)
    except MagentoError as exc:
        print(short_error(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
