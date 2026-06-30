# Environment

Default env file:

`~/.config/commerce-rest/.env`

Required variables:

- `MAGENTO_REST_BASE_URL`: Base URL ending at `/rest`, for example `https://host/rest`.
- `MAGENTO_CONSUMER_KEY`
- `MAGENTO_CONSUMER_SECRET`
- `MAGENTO_ACCESS_TOKEN`
- `MAGENTO_ACCESS_TOKEN_SECRET`

Optional variables:

- `MAGENTO_WEBSITE_CODE`: Preferred website code for scoped checks.
- `MAGENTO_STORE_CODE`: Store code used in REST URLs. In the staging environment, `all`, `store_row`, `store_gb`, and `store_de` work; `default` and `admin` return HTTP 400 for REST. Use `all` for cross-site diagnostics unless a specific website/store is requested.
- `MAGENTO_TIMEZONE`: Timezone for today/yesterday windows, for example `Europe/Madrid`.
- `MAGENTO_STOCK_ID`: Legacy fallback only. Prefer website stock autodiscovery.
- `MAGENTO_CA_BUNDLE`: Path to a PEM CA bundle when staging uses a private CA.
- `MAGENTO_SSL_VERIFY`: Set to `false` only for explicit staging diagnostics when the local Python trust store cannot validate the host certificate.

Security rules:

- Do not echo the env file.
- Do not print token values, token secrets, signatures, nonces, or Authorization headers.
- Keep test output to endpoint names, status codes, counts, and sanitized error messages.
- Prefer `MAGENTO_CA_BUNDLE` over disabling SSL verification. If `MAGENTO_SSL_VERIFY=false` is used, mention it in the final report.
