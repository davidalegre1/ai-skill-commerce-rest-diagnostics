# Commerce REST Diagnostics Skill

![Commerce](https://img.shields.io/badge/Commerce-REST%20Diagnostics-111827)
![Python](https://img.shields.io/badge/Python-Operational%20Tooling-2563eb)
![API](https://img.shields.io/badge/API-Read%20Only%20First-16a34a)
![Status](https://img.shields.io/badge/Showcase-Anonymized-f97316)

## Executive Summary

This repository showcases a Python-based operational diagnostics skill for Adobe Commerce / Magento REST APIs.

The skill is designed for support and engineering scenarios where teams need fast answers about products, inventory, orders, customers, coupons, carts, and export status without exposing credentials or mutating production data.

## Why It Matters

Operational questions often arrive as urgent, ambiguous requests: "Why can this SKU not be purchased?", "Was this order exported?", "Is this customer active?", "Which carts are abandoned?" This skill turns those questions into repeatable, read-only API diagnostics.

| Operational Need | Technical Capability |
|---|---|
| Product purchasability | Product status, salable inventory, website stock resolution |
| Order export checks | Filtered order search and custom field interpretation |
| Customer support | Customer activity and verification checks |
| Coupon diagnostics | Rule/code lookup and status reporting |
| Incident triage | Narrow REST calls with JSON output for evidence |

## Diagnostic Flow

```mermaid
flowchart TD
    Q["Operational Question"] --> E["Entity and Scope Detection"]
    E --> A["Credential-Safe REST Client"]
    A --> S["Narrow SearchCriteria Query"]
    S --> C["Custom Field Interpretation"]
    C --> R["Evidence-Based Summary"]
    R --> N["Caveats and Next Checks"]
```

## What This Skill Demonstrates

- Python automation for real operational workflows.
- REST API diagnostics with OAuth 1.0a request signing.
- Read-only-first posture for production-like environments.
- Schema discovery and custom field mapping without leaking data.
- Practical support tooling that reduces manual investigation time.

## Skill Contents

| Path | Purpose |
|---|---|
| `skill/SKILL.md` | Main diagnostic workflow and operational playbook |
| `skill/scripts/magento_client.py` | Credential-safe REST client and OAuth signing |
| `skill/scripts/magento_diag.py` | CLI diagnostics for products, inventory, orders, customers, coupons, and carts |
| `skill/scripts/magento_call.py` | Raw read-only REST helper |
| `skill/references/` | Environment, query playbooks, and anonymized custom-field notes |

## Anonymization Note

The original operational context has been generalized. This repository does not include company names, customer data, order data, hostnames, credentials, real counts, internal store codes, or private integration names.

## Portfolio Context

This skill reflects the scraper and operational automation part of my background: building Python tools that connect APIs, extract evidence, handle messy real-world systems, and give teams reliable answers quickly.

