# Custom Fields

This file records the kind of custom fields that can be discovered from a live Commerce schema or response payload. Field names below are anonymized examples.

## ERP Export

Use the order attribute `is_exported_to_erp`.

Important behavior:

- `is_exported_to_erp` is filterable with `searchCriteria`.
- It may not appear in the default order response payload, so use filters for checks/counts.
- Validation should confirm that positive, negative, and null states can be counted independently.
- For production incidents, report only aggregate status and investigation steps, not raw customer/order data.

Do not infer ERP status from `exported_to`.

## Fulfillment / Warehouse Export

Live discovery may expose `extension_attributes.exported_to` on orders. This field identifies fulfillment/logistics destinations, not ERP. Example values include:

- `legacy_provider`
- `fulfillment_provider`
- `fulfillment_provider`
- `marketing_provider`
- empty/null

`legacy_provider` is the old shipping/warehouse provider. It is not ERP.

## fulfillment provider Export

Use `extension_attributes.exported_to = fulfillment_provider`.

Magento accepts `searchCriteria` filters on `exported_to`, so use direct filters instead of scanning orders:

- `exported_to eq fulfillment_provider`
- `exported_to null`
- `exported_to neq fulfillment_provider`

## Customer Login/Active State

Customer responses expose standard fields and useful extension attributes:

- `extension_attributes.is_active`
- `extension_attributes.is_email_verified`
- `extension_attributes.is_subscribed`
- `extension_attributes.is_test`
- `extension_attributes.public_id`

Failed-login root cause may still require logs or a custom read-only endpoint if lockout/password failure details are not exposed through REST.
