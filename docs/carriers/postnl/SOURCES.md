# PostNL API sources

All files downloaded on **2026-11-13**. API version: **v4** ("future-proof APIs"). Decisions and
differences from the story are in `../../decisions.md` (ADR-008).

## OpenAPI specs (live sandbox swagger)

| File | Source URL | Version |
|---|---|---|
| `shipment-v4.json` | https://api-sandbox.postnl.nl/shipment/delivery/v4/labelconfirm?swagger | v4 (OpenAPI 3.0.0) |
| `barcode-v4.json` | https://api-sandbox.postnl.nl/shipment/delivery/v4/barcode?swagger | v4 (OpenAPI 3.0.0) |
| `label-v4.json` | https://api-sandbox.postnl.nl/shipment/delivery/v4/label?swagger | v4 (OpenAPI 3.0.0), not used |
| `confirm-v4.json` | https://api-sandbox.postnl.nl/shipment/delivery/v4/confirm?swagger | v4 (OpenAPI 3.0.0), not used |

Production specs are at the same paths on `https://api.postnl.nl`.

## Documentation pages

The pages below come from the developer portal's documentation bundle. The portal at
https://developer.postnl.nl/docs/ renders this bundle:
`https://developer.postnl.nl/api/assets/blt43aa441bfc1e29f2/blt16db21cc81457d11/6aeb51f8fb92b9e1eb68fa9e/2026-04-11-portal.zip`
(bundle dated 2026-04-11, sha256 `2b2de633a4db0c846b4794b03856515263655a026d72266e70eff1c43766bc16`).
Each file is the bundle's `documents/portal/llms-pages/http/<path>`, with the HTML converted to plain Markdown.

| File | Bundle path (under `llms-pages/http/`) |
|---|---|
| `getting-started-v4.md` (environments, **auth: `apikey` header**) | `getting-started-future-proof-api-s/how-to-get-started/how-to-get-started-future-proof-api-s.md` |
| `migration-guide-v2-to-v4.md` | `getting-started-future-proof-api-s/how-to-get-started/future-proof-api-s-migration-guide.md` |
| `shipment-v4-overview.md` | `future-proof-api-s-v4/endpoints-v4/shipment-v4/overview.md` |
| `shipment-v4-create-shipment.md` | `future-proof-api-s-v4/endpoints-v4/shipment-v4/create-shipment.md` |
| `shipment-v4-guidelines.md` | `future-proof-api-s-v4/endpoints-v4/shipment-v4/guidelines.md` |
| `barcode-v4-create-barcodes.md` | `future-proof-api-s-v4/endpoints-v4/barcode-v4/create-barcodes.md` |
| `barcode-v4-guidelines.md` | `future-proof-api-s-v4/endpoints-v4/barcode-v4/guidelines.md` |
| `products-nl-domestic-nl-be.md` | `future-proof-api-s-v4/reference-data-future-proof-apis/products-services-dutch-domestic-nl-nl-nl-be.md` |
| `products-nl-international.md` | `future-proof-api-s-v4/reference-data-future-proof-apis/products-services-dutch-international-nl-eu-nl-non-eu.md` |
| `errors-warnings-v4.md` | `future-proof-api-s-v4/reference-data-future-proof-apis/overview-errors-warnings.md` |
| `reference-codes-v4.md` | `future-proof-api-s-v4/reference-data-future-proof-apis/reference-codes-future-proof-apis.md` |

Also consulted: the changelog at https://developer.postnl.nl/operational-status/changelog/. It covers the
V4 rollout (May 2025), automatic S10 barcodes for V4 (2026-03-10) and the Shipment-and-Return label
phase-out (2026-07-01).

## Shippingstatus v2 (tracking, story 09)

Downloaded on **2026-11-14**. PostNL has **no Shipping Status v4** yet (ADR-014): the bundle has no v4
status page, and every v4 status path on the sandbox answers 404. These files are API version **v2**.

| File | Source |
|---|---|
| `shippingstatus-v2.json` | https://api-sandbox.postnl.nl/shipment/v2/status/swagger.json (OpenAPI, `info.version` V2) |
| `shippingstatus-v2-overview.md` | bundle `api-v2/endpoints-v2/send-track/shippingstatus/overview.md` |
| `shippingstatus-v2-guidelines.md` | bundle `api-v2/endpoints-v2/send-track/shippingstatus/guidelines.md` |
| `shippingstatus-v2-get-status-by-barcode.md` | bundle `api-v2/endpoints-v2/send-track/shippingstatus/get-status-by-barcode.md` |
| `shippingstatus-v2-get-status-by-reference.md` | bundle `api-v2/endpoints-v2/send-track/shippingstatus/get-status-by-reference.md` |
| `shippingstatus-v2-get-updated-status-by-customer-number.md` | bundle `api-v2/endpoints-v2/send-track/shippingstatus/get-updated-status-by-customer-number.md` |
| `shippingstatus-v2-tt-status-codes.md` | bundle `api-v2/reference-data/t-t-status-codes.md` (status and event code tables, converted to Markdown) |

The bundle is the same `2026-04-11-portal.zip` as above (same sha256); its v2 pages are dated 2026-11-04.

## Test fixtures

`shipping_integrations/shipping/tests/fixtures/postnl/*.json` are **derived from these specs**:
the response schemas, plus the error and warning messages documented in `errors-warnings-v4.md`. They
are not sandbox captures, because no sandbox API key was available. Replace them with redacted sandbox
responses when the acceptance run is done.

The `status_*.json` fixtures follow `shippingstatus-v2.json` and the examples in the v2 pages (timestamps
`dd-mm-yyyy HH:MM:SS`, Amsterdam time). `status_codes.json` is the complete status code list from
`shippingstatus-v2-tt-status-codes.md`. `status_sandbox_multicollo.json` is a **sandbox capture**
(2026-11-14, a multicollo shipment). The customer code, customer number and addresses were replaced
with the test values (`DEVC`, `11223344`, the factory addresses).

## Tracking Webhook v1 (story 10)

Checked on **2026-11-14**: PostNL hasn't published it (ADR-015). The docs bundle above is unchanged (same
sha256) and has no webhook pages, and the changelog has no entry for it. The only source is PostNL's Q&A
"Renewed APIs and IT integrations" (19-03-2026):
https://www.postnl.nl/api/assets/blt43aa441bfc1e29f2/bltc95e471d26d81c25/69bbd1ec6489cb823a37ddcc/questions-and-answers-renewed-apis-and-it-integrations-eng-19032026.pdf
It announces the webhook and ShippingStatus v4 for the end of 2026, with no technical details.

## Return v4 (story 12)

Downloaded on **2026-11-15** (ADR-017). API version **v4**. The live sandbox swagger is identical to the
bundle's `src/spec/ReturnV4/ReturnV4.json`. The pages come from the same `2026-04-11-portal.zip` (same sha256),
converted from HTML to plain Markdown.

| File | Source |
|---|---|
| `return-v4.json` | https://api-sandbox.postnl.nl/shipment/delivery/v4/return/generate?swagger (OpenAPI 3.0.0, `info.version` v4) |
| `return-v4-overview.md` | bundle `future-proof-api-s-v4/endpoints-v4/return-v4/overview.md` |
| `return-v4-guidelines.md` | bundle `future-proof-api-s-v4/endpoints-v4/return-v4/guidelines.md` |
| `return-v4-create-return-shipment.md` | bundle `future-proof-api-s-v4/endpoints-v4/return-v4/create-return-shipment.md` |
| `products-return-nl-be.md` | bundle `future-proof-api-s-v4/reference-data-future-proof-apis/return-products-services-netherlands-and-belgium.md` |

Label in the Box (`returnOptions` on Shipment v4) is described in `reference-codes-v4.md` and the
v2→v4 product conversion matrix (bundle `product-conversion-matrix-v2-to-v4.md`, not copied).

The `return_*.json` fixtures follow **sandbox captures** of 2026-11-15 (dev account): the response shape is
kept (no `traceId`, no `warnings`, `outputType` "PDF", `PrintcodeLabel` for retailPrint). The customer
code, barcodes and PDFs were replaced with the test values. `error_400_return_product.json` is the sandbox's
answer to a return from DE.
