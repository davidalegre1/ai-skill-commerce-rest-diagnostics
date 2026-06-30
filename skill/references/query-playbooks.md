# Query Playbooks

## Products And Inventory

- Product by SKU: `GET /V1/products/:sku`
- Websites: `GET /V1/store/websites`
- Stock for website: `GET /V1/inventory/stock-resolver/website/:website_code`
- Salable qty: `GET /V1/inventory/get-product-salable-quantity/:sku/:stock_id`
- Is salable: `GET /V1/inventory/is-product-salable/:sku/:stock_id`
- Requested qty check: `GET /V1/inventory/is-product-salable-for-requested-qty/:sku/:stock_id/:qty`

For "why is SKU not available":

1. Fetch product.
2. Check `status`, `visibility`, `type_id`, price, websites, custom attributes, and extension attributes.
3. Discover website stocks.
4. Check salability and salable qty for each relevant website stock.
5. If configurable/bundle/grouped, inspect child items before concluding.

Required ACL for full website stock autodiscovery:

- `Magento_Backend::store` to list websites/store views.
- `Magento_InventorySalesApi::stock` to resolve website stock IDs and check salable inventory.

## Orders

- Search orders: `GET /V1/orders` with `searchCriteria`.
- Order by increment id: filter `increment_id eq <value>`.
- Today/yesterday: filter `created_at from/to` using `MAGENTO_TIMEZONE`, formatted as Magento timestamps.
- Refund check: inspect `total_refunded`, `base_total_refunded`, and credit memo endpoints if available.
- Discount check: inspect `discount_amount`, `base_discount_amount`, `coupon_code`, `applied_rule_ids`, and line-item discounts.
- Invoiced but not shipped: compare invoiced/shipped quantities and invoice/shipment totals; use invoices/shipments endpoints if order fields are insufficient.

ERP/fulfillment provider export questions depend on custom fields. Read `custom-fields.md` before answering.

Current ERP field:

- `is_exported_to_erp`
- Direct `searchCriteria` filtering works.
- Use `is_exported_to_erp eq 1` for exported to ERP.
- Use `is_exported_to_erp eq 0` for not exported to ERP.

Current fulfillment export field:

- `extension_attributes.exported_to`
- Direct `searchCriteria` filtering on `exported_to` works.
- Observed values include `legacy_provider`, `fulfillment_provider`, `fulfillment_provider`, `marketing_provider`, and null/empty.
- `legacy_provider` is the old shipping/warehouse provider, not ERP.

## Customers

- Search customers: `GET /V1/customers/search` with `email eq <email>`.
- Customer orders: first find customer, then search orders by `customer_id` or `customer_email`.
- Active/login questions: inspect standard fields and extension attributes. If no lockout or active flag is exposed, report the REST limitation.

## Coupons

- Search coupon: `GET /V1/coupons/search` with `code eq <code>`.
- Fetch related sales rule if `rule_id` is returned.
- Evaluate `is_active`, date range, usage limits, website/customer group scope, and times used.

## Carts

- Search carts: `GET /V1/carts/search`.
- Abandoned carts: filter `is_active eq 1`, `items_count gt 0`, and `updated_at from <now-hours>`.
- Guest carts may have masked IDs; do not assume customer email exists.
