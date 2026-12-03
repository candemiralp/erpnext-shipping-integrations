# PostNL and other carriers

Design: [ADR-008](../decisions.md#adr-008--postnl-adapter-outbound-labels-story-06-2026-11-13), [ADR-007](../decisions.md#adr-007--label-workflow-and-the-external-carrier-story-05-2026-11-13).
PostNL's specs: [`docs/carriers/postnl/`](../carriers/postnl/).

## PostNL

Carrier code `postnl`: outbound NL → NL / BE / DE through PostNL's v4 APIs. It creates pre-announced labels:
PDF, 10x15 portrait (A6), one per parcel.

### Carrier Account

Carrier **PostNL**, then:

- **Environment**: *Sandbox* uses `api-sandbox.postnl.nl`, *Production* uses `api.postnl.nl`.
- **API Key**: from Mijn PostNL Zakelijk → *API management*. The key needs access to the v4 Shipment API and
  to Shippingstatus v2 (tracking); for the sandbox, request it through PostNL support. PostNL v4 uses this
  key only, not OAuth.
- **Customer Code** (e.g. `DEVC`) and **Customer Number**: PostNL checks them together with the key.
- **Sender Address**: an NL address of the company, with an email. PostNL requires the sender's company name
  and email.

**Test connection** reserves one PostNL barcode. PostNL has no cheaper check, and the barcode costs nothing.

### Products

One row per (`OUTBOUND`, country, service level) your PostNL contract covers. *Carrier Product* is one of the
tokens below, or several joined with `+` (e.g. `signature+stated_address_only`). A service without a row isn't
offered for that country. An unknown token, or one for another country, blocks submit.

| Token | Means | Countries |
|---|---|---|
| `standard` | parcel, no extra services | NL, BE |
| `signature` | signature on delivery | NL, BE |
| `stated_address_only` | no delivery to neighbours (`NO_NEIGHBOUR`) | NL, BE |
| `age_check_18` | ID check 18+ | NL |
| `insured` | increased liability, up to EUR 5,000 (the Shipment's value of goods) | NL, BE |
| `eu_track_trace` | Parcel EU Track & Trace | DE |
| `eu_insured` | Parcel EU Insured (up to EUR 50) | DE |
| `eu_insured_plus` | Parcel EU Insured Plus (up to EUR 500) | DE |

Typical rows: NL and BE `STANDARD → standard`, `SIGNATURE → signature`, `NO_NEIGHBOUR → stated_address_only`;
NL `AGE_CHECK_18 → age_check_18`; `INSURED → insured`; DE `STANDARD → eu_track_trace` and
`INSURED → eu_insured_plus`. Options on a Shipment need their own rows.

Return products (direction `RETURN`) are in [Returns](08-returns.md#postnl-return-products).

### Checks before the call

- Parcels: up to 31.5 kg each. Up to 50 per Shipment to NL/BE (one multicollo shipment), exactly one to DE.
- The receiver needs an email for BE and DE.
- PostNL's field lengths apply: 35 characters for name, company and city.

### Labels

- Barcodes are reserved and stored first, then one call creates the labels and pre-announces the parcels.
- After a timeout the Shipment is `UNKNOWN`, and **Resolve** sends the same barcodes again. PostNL accepts a
  pre-announcement for a barcode until it is scanned, so no second set of parcels is created. This is still
  to be confirmed in the sandbox (ADR-008).
- PostNL can't cancel a label. **Void labels** voids it in ERPNext only: destroy the printed label. Whether
  unused labels are free is still to be confirmed with PostNL (ADR-013).
- Each parcel gets a tracking URL on `jouw.postnl.nl`. Parcels to DE also get PostNL's **partner tracking
  number** (the last-mile carrier's), shown on the parcel.
- Print the PDF at **100% scale** (no "fit to page"): PostNL forbids scaling labels. Check that a test print
  scans before going live ([Printing](05-printing.md#thermal-printer-vevor)).

### Tracking

PostNL tracking uses Shippingstatus **v2**, because there is no v4 status API yet (ADR-014). It makes one call
per parcel and reads the full history.

- A parcel returned to the sender shows `RETURNED_TO_SENDER`, not `DELIVERED`.
- A **return** parcel that arrives with us ("return shipment delivered", `J63`) is `DELIVERED` (ADR-018).
- PostNL code 14 ("pre-alerted, definitely not accepted", about ten days after a label PostNL never received)
  is `EXCEPTION`: hand the parcel over or void the label. On the sandbox every parcel gets it, because
  sandbox parcels are never scanned.
- An unknown PostNL code is shown as `IN_TRANSIT` (sorting phase) or `EXCEPTION`, and logged once in the
  Shipping Log (`postnl_status`), so the map can be completed.

## External carrier

For labels made elsewhere (e.g. by a marketplace). A Carrier Account with carrier **External** can be selected
on a Shipment, but it never creates labels: **Create label** fails with a clear message. Register the tracking
numbers through `register_external_label` ([For developers](12-developers.md#label-api)). The parcels keep the
real carrier's code, so tracking can use that carrier when it is installed; otherwise they aren't tracked.

## More carriers

Other apps register carriers through the `shipping_carriers` hook
([For developers](12-developers.md#registering-a-carrier-adapter)).
