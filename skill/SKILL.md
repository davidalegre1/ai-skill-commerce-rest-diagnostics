---
name: magento-commerce-rest
description: Diagnose Adobe Commerce/Magento 2.4.x REST data for products, salable inventory by website stock, orders, customers, coupons, and carts. Use when Codex needs to answer operational Magento questions such as why a SKU cannot be purchased, what inventory exists per website, whether orders were exported, whether a customer is active or has orders, whether a coupon is active, or which carts/orders match date/status filters, using OAuth 1.0a integration credentials from environment variables.
---

# Magento Commerce REST

## Core Rules

- Treat all operations as read-only unless the user explicitly asks for a write.
- Load credentials from `~/.config/commerce-rest/.env` by default, or from `MAGENTO_ENV_FILE` when set.
- Never print OAuth secrets or full Authorization headers.
- Use PaaS/on-prem REST paths: `<base>/rest/<store_code>/V1/...`. Do not use SaaS IMS/Bearer-token patterns for this environment.
- Prefer live schema discovery when custom integration fields matter, especially ERP/fulfillment provider export fields.
- Resolve salable inventory per website. Do not assume a single global stock ID.

## Quick Start

Use `scripts/magento_diag.py` for common diagnostics:

```bash
python3 <path-to-skill>/scripts/magento_diag.py access-test
python3 <path-to-skill>/scripts/magento_diag.py discover-stocks
python3 <path-to-skill>/scripts/magento_diag.py product-status --sku 12345
python3 <path-to-skill>/scripts/magento_diag.py inventory --sku 12345
python3 <path-to-skill>/scripts/magento_diag.py orders-not-exported-erp --status complete
python3 <path-to-skill>/scripts/magento_diag.py latest-exported --system fulfillment_provider
python3 <path-to-skill>/scripts/magento_diag.py order-export-status --increment-id 100012345 --system erp
python3 <path-to-skill>/scripts/magento_diag.py orders-created --window today
python3 <path-to-skill>/scripts/magento_diag.py customer-status --email customer@example.com
python3 <path-to-skill>/scripts/magento_diag.py coupon-status --code WELCOME10
python3 <path-to-skill>/scripts/magento_diag.py order-refund-discount --increment-id 100012345
python3 <path-to-skill>/scripts/magento_diag.py abandoned-carts --hours 24
python3 <path-to-skill>/scripts/magento_diag.py invoiced-not-shipped
```

Use `scripts/magento_call.py` for raw read-only requests:

```bash
python3 <path-to-skill>/scripts/magento_call.py GET /V1/store/websites
```

## Workflow

1. Parse the user question into entity, identifier, scope, and timeframe.
2. Load env and run `access-test` if the session has not already verified connectivity.
3. For SKU inventory or purchasability questions, run `discover-stocks` and query every relevant website stock unless the user names a website.
4. Query the narrowest endpoint with `searchCriteria`, `fields`, pagination, and date bounds. Use `is_exported_to_erp` for ERP and `exported_to` for fulfillment systems such as fulfillment provider, fulfillment provider, mail marketing, and legacy provider.
5. Report evidence with endpoint-level caveats. If a required ERP/fulfillment provider/customer-lock field is not exposed by REST, say that clearly and recommend schema or custom endpoint discovery.

## References

- Read `references/environment.md` before changing env expectations.
- Read `references/query-playbooks.md` when mapping natural-language questions to endpoints.
- Read `references/custom-fields.md` before answering ERP/fulfillment provider export questions; update it after discovering real extension/custom attributes.
