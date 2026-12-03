# Decisions (ADR log)

Short records of decisions and of differences found between the stories and reality (carrier API
specs, sandbox behaviour, installed apps). Newest at the bottom. Format: context → decision →
consequences. An accepted ADR isn't rewritten: a new ADR supersedes it.

---

## ADR-001 — App boundary, module and extension points (story 01, 2026-11-13)

**Context.** The app must be usable by consumer apps (bol, Shopify, Zalando, …), but it
must not know about them.

**Decision.**
- `required_apps = ["erpnext"]` and nothing else. No imports from, and no mentions of,
  marketplace or e-commerce apps.
- One Frappe module, **Shipping** (`shipping_integrations/shipping/`). Its layers are
  `core/` (pure), `carriers/` (pure adapters), `services/` (frappe-aware), `doctype/`
  and `tests/`.
- Other apps extend this one only through two hooks: `shipping_carriers` (story 02) and
  `shipping_event_handlers` (story 11). Code to run is resolved only from hooks, never
  from strings stored in the database.
- Roles: **Shipping User** and **Shipping Manager**, both with desk access. They are
  created by `install.ensure_roles()` from `after_install` and `after_migrate`. Their
  permissions are added by the stories that add DocTypes.
- Custom fields on core DocTypes live in `setup/custom_fields.py`, use the `si_` prefix,
  and are applied with `create_custom_fields(CUSTOM_FIELDS, update=True)` from
  `after_install` and `after_migrate`.

**Consequences.** `bench migrate` re-applies roles and custom fields, so a deleted role or
field comes back. Install functions raise on failure. Nothing is swallowed.

---

## ADR-002 — ERPNext core Shipment: investigation and field ownership (story 01, 2026-11-13)

Inspected on the bench: ERPNext **15.125.0** (`erpnext/stock/doctype/shipment/`,
`shipment_parcel/`, `shipment_delivery_note/`, `shipment_parcel_template/`, and
`delivery_note.make_shipment`).

### 1. Fields

Shipment is submittable, named `SHIPMENT-.#####`, with `track_changes` on.

**Pickup (from)**

| Field | Type | Options / notes |
|---|---|---|
| `pickup_from_type` | Select | `Company` / `Customer` / `Supplier`, default `Company` |
| `pickup_company` / `pickup_customer` / `pickup_supplier` | Link | shown for the matching type; `validate` clears the other two |
| `pickup` | Data (hidden, read-only) | the party name, set by `validate` |
| `pickup_address_name` | Link Address | **reqd**; must be linked to the party (Dynamic Link) |
| `pickup_address` | Small Text (read-only) | address display |
| `pickup_contact_name` | Link Contact | mandatory unless the type is Company; must be linked to the party |
| `pickup_contact_person` | Link User | mandatory if the type is Company |
| `pickup_contact_email` | Data (hidden, read-only) | |
| `pickup_contact` | Small Text (read-only) | contact display (HTML `<br>` separated) |

**Delivery (to)**: the mirror set, with `delivery_to_type` (default `Customer`),
`delivery_company/customer/supplier` and `delivery_to` (hidden).
`delivery_address_name` (Link Address, **reqd**), `delivery_address`,
`delivery_contact_name` (mandatory unless Company), `delivery_contact_email`, `delivery_contact`.
There is no `delivery_contact_person`.

**Parcels.** `shipment_parcel` is a Table of **Shipment Parcel**:

| Field | Type | Notes |
|---|---|---|
| `length`, `width`, `height` | Float | cm; optional; `validate`: ≥ 0 |
| `weight` | Float | kg, **reqd**; `validate`: > 0 |
| `count` | Int | **reqd**, default 1; `validate`: ≥ 1 |

`parcel_template` (Link **Shipment Parcel Template**: length/width/height/weight all reqd)
and the `add_template` button add a row from a template (client side only).
`total_weight` (Float, read-only, "kg") = Σ weight × count, computed in `validate`.

**Delivery Notes.** `shipment_delivery_note` is a Table of **Shipment Delivery Note**:
`delivery_note` (Link, **reqd**) and `grand_total` (Currency, read-only, set from the DN's
`base_grand_total` in `validate`).

**Shipment details**

| Field | Type | Notes |
|---|---|---|
| `value_of_goods` | Currency | **reqd**; `validate` replaces it with Σ DN `grand_total` when there are DN rows |
| `pickup_date` | Date | **reqd**, `allow_on_submit`; not in the past (checked when new or changed) |
| `pickup_from` / `pickup_to` | Time | **reqd**, `allow_on_submit`, default 09:00 / 17:00; to > from |
| `description_of_content` | Small Text | **reqd** |
| `shipment_type` | Select | `Goods` / `Documents`, default Goods |
| `pickup_type` | Select | `Pickup` / `Self delivery`, default Pickup |
| `pallets` | Select | `No` / `Yes`, default No |
| `incoterm` | Link Incoterm | |

### 2. "Shipment Information" fields

| Field | Type | Flags |
|---|---|---|
| `service_provider` | **Data** (free text, not a Select) | no_copy |
| `shipment_id` | Data | no_copy |
| `shipment_amount` | Currency | no_copy |
| `status` | Select `Draft / Submitted / Booked / Cancelled / Completed` | read_only, no_copy. Controller sets Draft (validate), Submitted (on_submit), Cancelled (on_cancel). Nothing in core sets Booked or Completed; the list view shows Booked as green. |
| `carrier` | Data | no_copy |
| `carrier_service` | Data | no_copy |
| `awb_number` | Data | no_copy |
| `tracking_url` | Small Text | read_only, **hidden**, no_copy |
| `tracking_status` | Select `"" / In Progress / Delivered / Returned / Lost` | **allow_on_submit**, no_copy |
| `tracking_status_info` | Data | read_only, no_copy |

**Decision: what this app writes on Shipment**

| Field | Written? | Value |
|---|---|---|
| `carrier` | **yes** | carrier display name from the adapter |
| `carrier_service` | **yes** | the carrier product/service used |
| `awb_number` | **yes** | tracking number of the **first** parcel |
| `tracking_url` | **yes** | tracking URL of the first parcel |
| `tracking_status` | **no** | see below |
| `tracking_status_info` | **no** | follows `tracking_status` |
| `service_provider` | **no** | see below |
| `shipment_id`, `shipment_amount`, `status` = Booked | deferred | decided in story 05 (label workflow) |

- **`tracking_status` is not written.** Its options cannot express our `ParcelStatus`
  without losing meaning:
  - `CREATED` and `PRE_ANNOUNCED` (not yet with the carrier) have no option; blank and
    "In Progress" both mislead.
  - `EXCEPTION` is not "Lost", and `CANCELLED` has no option at all.
  - "Lost" has no `ParcelStatus` counterpart; carriers report exceptions, not losses.
  - One Shipment can have several parcels in different states, so one value would be an
    aggregate that hides the difference.

  The canonical status lives on **Shipping Parcel** (story 04).
- **`service_provider` is not written.** In core it is free Data, not a fixed Select.
  By convention (erpnext_shipping) it names an aggregator (LetMeShip, Packlink, SendCloud).
  We talk to carriers directly. Our link to the contract is `si_carrier_account`
  (story 04), and `carrier` already holds the carrier name.

### 3. Submit, cancel, amend

- `validate`:
  - weight > 0, count ≥ 1, dimensions ≥ 0
  - pickup_to > pickup_from; pickup_date not before today (when new or changed)
  - the party for each side is set; address/contact are linked to that party (when new
    or changed)
  - every DN row is submitted and, for a Customer delivery, belongs to `delivery_customer`
  - no DN is listed twice, and no DN is in another **submitted** Shipment (row locks with
    `FOR UPDATE` on submit)
  - it also recomputes `value_of_goods` and `total_weight`, and sets status Draft
- `on_submit`: at least one parcel row, `value_of_goods > 0`, status → Submitted.
- `before_update_after_submit`: re-validates the pickup time window.
- `allow_on_submit` fields: **only** `pickup_date`, `pickup_from`, `pickup_to`, `tracking_status`.
  So `carrier`, `carrier_service`, `awb_number` and `tracking_url` cannot be changed by
  saving a submitted Shipment. This app writes them with `db_set` from services (story 05).
  That bypasses the update-after-submit check and does not re-run `validate`. It runs
  `before_change`/`on_change` but creates **no Version** entry, so label history is kept
  on Shipping Parcel and in comments, not in the Shipment's change log. Shipping Parcel is
  separate partly for this reason.
- **Cancel**: allowed for Stock Manager and System Manager (on_cancel → status Cancelled).
- **Amend**: `amended_from` exists, but **no role has the `amend` permission**, so Amend
  is not offered by default. Whether we add it (Custom DocPerm) is decided in story 04/08.
- Permissions: only Stock Manager and System Manager (full, except amend). The Shipping
  roles have **no** Shipment permissions yet; story 04 adds them.

### 4. `make_shipment` from Delivery Note

- Method: `erpnext.stock.doctype.delivery_note.delivery_note.make_shipment(source_name, target_doc=None)`
  (whitelisted). Used by the Delivery Note "Create → Shipment" button through
  `frappe.model.open_mapped_doc`. The button shows when the DN is submitted and the user
  can create Shipments.
- Condition: DN `docstatus = 1` and `is_return = 0`.
- Field map:

  | Delivery Note | Shipment |
  |---|---|
  | `company` | `pickup_company` |
  | `company_address` | `pickup_address_name` |
  | `company_address_display` | `pickup_address` |
  | `customer` | `delivery_customer` |
  | `contact_person` | `delivery_contact_name` |
  | `contact_email` | `delivery_contact_email` |
  | `grand_total` | `value_of_goods` (replaced in `validate` by Σ `base_grand_total`) |

- Postprocess:
  - appends a `shipment_delivery_note` row (`delivery_note`, `grand_total = base_grand_total`)
  - pickup contact = the **session user**: `pickup_contact_person`, `pickup_contact_email`,
    and a `pickup_contact` display of name, email and phone/mobile
  - delivery contact = `contact_person` or the customer's default contact, with a display
    (email, phone/mobile) and the email if it is missing
  - delivery address = `shipping_address_name` / `shipping_address`, else
    `customer_address` / `address_display`
- **Not filled:** parcels, `pickup_date`, `description_of_content`. Defaults apply for
  `pickup_from_type` (Company), `delivery_to_type` (Customer), times and types.
  Passing `target_doc` maps another DN into an existing Shipment and adds a row.

### 5. Existing extensions

Checked on `dev.localhost` and `test.localhost`:
- No **Custom Field**, **Property Setter** or **Client Script** for Shipment,
  Shipment Parcel or Shipment Delivery Note.
- The installed apps are frappe, erpnext and shipping_integrations. Their hooks have no
  `doc_events` or overrides for Shipment.
- `erpnext_shipping` is not installed. See ADR-003.

---

## ADR-003 — Incompatible with erpnext_shipping (story 01, 2026-11-13)

**Context.** `erpnext_shipping` (LetMeShip/Packlink/SendCloud) uses the same core Shipment
fields: `service_provider`, `shipment_id`, `carrier`, `carrier_service`, `awb_number`,
`tracking_url`, `tracking_status` and status Booked. Two apps writing those fields would
corrupt each other's data.

**Decision.** `install.check_conflicting_apps()` raises `frappe.throw` if `erpnext_shipping`
is installed on the site. It runs from `before_install`, so installing this app fails
before anything is written. It also runs from `after_migrate`, so installing
erpnext_shipping later makes the next migrate fail with the same message.

**Consequences.** To use this app, uninstall erpnext_shipping first. Once our data is in
the shared fields, there is no supported way to run both apps on one site.

---

## ADR-004 — Domain model, status machine and adapter contract (story 02, 2026-11-13)

**Context.** Every later story (labels, tracking, returns, DHL in phase 2) speaks the
vocabulary defined in `shipping/core/`. The story leaves a few details open; these are the
choices made.

**Decision.**
- **Enums** are `str, Enum` with value == name (they back Select fields from story 04).
  `Environment` (`Sandbox`, `Production`, matching the Carrier Account Select of story 03) is
  added for `AccountConfig.environment`.
- **Dataclasses validate themselves.** `__post_init__` raises `ShippingValidationError` with
  *every* violation of that object (not only the first). `Address.country` is stripped and
  upper-cased (ERPNext stores country codes lower case). `ShipmentRequest` turns `parcels`
  into a tuple and `options` into a frozenset; it requires parcel indexes `1..n`, an insured
  value > 0 when INSURED is requested, and zero or one reserved tracking number per parcel.
  A naive `TrackingEvent.occurred_at` raises `ValueError`: that is an adapter bug, not user data.
- **`AccountConfig`** holds `credentials` (secrets: client_id, client_secret, api_key,
  webhook_secret, …) apart from `customer_codes` (contract identifiers, shown in `repr`).
  Both are read-only mappings. `repr` shows credential keys only, every value as `***`.
  `product_map` is keyed by `(Direction, country, ServiceLevel)`.
- **`apply_event(current, event, *, last_event_at=None)`.** "Older" needs a reference time, so
  the parcel's newest applied event time is passed in (story 09). Rules: older or same status
  → `None`; final statuses are locked except `DELIVERED → RETURNED_TO_SENDER`; from any
  non-final status `EXCEPTION`, `RETURNED_TO_SENDER` and `CANCELLED` apply; after `EXCEPTION`
  any newer status applies (recovery may go back, e.g. to `IN_TRANSIT`); otherwise only
  progress forward applies.
- **`aggregate`** ranks `RETURNED_TO_SENDER` after `DELIVERED`, so a shipment shows
  `RETURNED_TO_SENDER` only when every active parcel is returned. An empty list raises
  `ValueError` (a Shipment without parcels has no status).
- **`BaseAdapter.validate`** holds the generic checks from `Capabilities` (direction,
  multi-parcel, label format, reserved numbers, route and services from
  `available_services`). Adapters extend it with `super().validate(...)`. An empty
  `available_services` means "route not served".
- **`tracking_url` returns `str | None`**, default `None`: not every carrier (e.g. `external`)
  has a public tracking page, and there is no capability flag for it.
- **Registry.** Core `load_adapters` / `get_adapter(adapters, code)` stay pure; the services
  wrapper `services/registry.get_adapter(code)` feeds them `frappe.get_hooks` and
  `frappe.get_attr`. Frappe merges dict hooks into `{code: [paths]}`; one code registered with
  two different paths raises `ImportError` instead of letting the last app silently win.
- **Contract suite** `core/testing/contract.AdapterContractTests` is a plain mixin, not a
  `TestCase`: Frappe's runner loads every `TestCase` imported into a test module. An adapter
  that doesn't override `create_labels` (e.g. `external`) must raise `CapabilityError`
  there. The purity test also covers `shipping/carriers/`.

**Consequences.** Story 09 must pass `last_event_at`. Stories 04/05 catch
`ShippingValidationError` from dataclass construction and merge its violations. A new
adapter proves itself by passing the contract suite with its own fixtures.

---

## ADR-005 — Carrier Account, HTTP client, auth and Shipping Log (story 03, 2026-11-13)

**Context.** Story 03 adds credential storage, one HTTP client for every adapter, pluggable
auth and an integration log. The story leaves some details open, and one rule needed
tightening so that a label is never paid for twice.

**Decision.**
- **Non-idempotent calls are never retried once they may have reached the carrier.** With
  `idempotent=False`, a read timeout, **502, 504**, or a connection dropped after the request
  was sent raise `CarrierTransientError(ambiguous=True)` without a retry. The story only names
  the read timeout; a gateway error can hide a label the carrier did create. A 503, a connect
  timeout, or a connection that was never established (urllib3 `NewConnectionError`) are
  retried, because the request didn't reach the carrier.
- **Retry budget.** At most 3 retries (4 attempts), with backoff 1/2/4 s plus up to 50% jitter.
  This applies to 429 too, which is retried for every call because the carrier rejected it
  unprocessed. `Retry-After` (seconds or an HTTP date) is honoured, capped at 60 s; without it
  the backoff applies.
- **Other statuses.** Other 4xx (405, 409, …) → `CarrierValidationError`, not retried (a 409
  duplicate must never be retried). 3xx → `CarrierServerError`; redirects are not followed.
  The 401 refresh-and-retry doesn't count against the retry budget.
- **Pure `shipping/http/`.** `auth.py`, `client.py` and `redaction.py` import no frappe and are
  covered by the purity test. `redact` lives in `http/redaction.py` because the client redacts
  before calling `on_call`. `services/log.py` re-exports it.
- **Redaction.** Keys are compared lower case without `-`/`_`. A key is redacted if it equals
  `authorization`, `key` or `apikey`, or ends in `apikey`, `token`, `secret` or `password`.
  So `X-Api-Key`, `accessToken` and `webhook_secret` are caught, and `tracking_key` is kept.
  Bytes and base64 strings over 1 KB (labels inside JSON) become `<binary N bytes>`. Non-text
  bodies are replaced the same way, and log text is cut at 64 KB. As a second line of defence,
  the client and the log also replace the account's secret values (and this call's auth
  header values) wherever they appear, e.g. echoed in an error body or a violation.
- **Auth contract.** `BaseAdapter` gains `make_auth(account, *, cache, session) -> AuthStrategy |
  None` (default `None`), `parse_error(response) -> list[str]` (default `[]`, so the client uses
  a generic violation) and `ping(account)` (optional: by default a no-op, so Test connection
  checks only authentication).
- **Token cache.** Strategies get a cache *slot* already scoped to the account
  (`get/set(value, ttl)/delete`), so the story's constructor signatures stay as written. The
  key is `si_token::{account}::{sha256(client_id)[:16]}`. TTL = `expires_in − 30 s`; nothing is
  cached when that is ≤ 0. OAuth2 authenticates the client with HTTP Basic (RFC 6749 §2.3.1);
  story 06 verifies this against PostNL.
- **`ApiKeyForJwt`** follows the DHL Parcel style: `{userId, key}` → `accessToken`,
  `accessTokenExpiration`, `refreshToken`, `refreshTokenExpiration` (epoch seconds), with a
  separate `refresh_url`. `invalidate()` drops only the access token, so the refresh token is
  tried first; a rejected refresh falls back to the key. To be verified against DHL in phase 2.
- **`on_call`** gets one `CallRecord` per `request()` (attempt count, last response). The rate
  limiter runs before every attempt, because the carrier counts every request.
- **Rate limiter.** `INCR` + `EXPIRE 120` in one pipeline on key `si_rate::{account}::{minute}`.
  Any Redis error → `CarrierTransientError`. A refusal is reported like any failed call.
- **Shipping Log rows join the caller's transaction.** A caller that rolls back after a
  carrier failure (story 05) writes its row again after the rollback. **Test connection**
  therefore returns `{ok, message}` instead of throwing, so the failure row isn't rolled back.
  The form shows the translated message.
- **Retention setting.** `log_retention_days` (default 90) on Shipping Settings. Like every
  scheduled job (story 14), the daily cleanup does nothing while `enabled` is off.
- **Carrier Account details.** `carrier` is a Select with no options in the JSON; the form
  fills them from the registry, and `validate` checks the code is registered. New accounts
  are disabled by default. `sender_address` is optional but, when set, must be linked to the
  company. `rate_limit_per_minute` ≥ 1.

**Consequences.** Story 05 must treat `ambiguous=True` as `UNKNOWN` for 502/504 too. Adapters
build their auth in `make_auth` and their error parsing in `parse_error`. Tests reuse
`shipping/tests/fakes.py` (scripted session, OAuth test adapter) and `tests/utils.py`
(company, address, accounts). The test site skips the setup wizard, so the fixtures create
the default Address Template and the "Transit" Warehouse Type themselves.

---

## ADR-006 — Shipment extension, Shipping Parcel, address parsing and validation (story 04, 2026-11-13)

**Context.** A Shipment must hold everything a label needs and be checked before any carrier
call. The story leaves the parser's edge cases, how problems are combined, and the Shipment
permissions (deferred in ADR-002) open.

**Decision.**
- **Parser (`core/address.split_street`).** Commas and whitespace collapse to one space. The
  house number is the last number token that only a valid addition follows (a lazy street, an
  anchored addition), so `Straat van de 5e Mei 4`, `Platz der 17. Juni 2` and `Plein 1944 12` parse.
  Additions: 1–3 letters, attached or after a space (`12a`, `12 A`, `12 bis`, `12 hs`, `12 III`), or
  `-`/`/` plus up to 4 characters, kept with the separator (`12-3` → `-3`, so a DE range `1-3`
  keeps its meaning). BE also takes `bus`/`boîte`/`boite`/`bte` + box → `bus 3`. Additions keep
  the user's case. `Hauptstr.5` (no space after the dot) is accepted.
- **Never guess.** Everything else raises `ShippingValidationError`: no number, a number first,
  unknown trailing text (`12 achter`), `12A-3`, more than 5 digits, a street without letters, and a
  street that itself ends in a short (1–3 digit) number or a number with a letter addition
  (`Kerkstraat 12 3`, `Kerkstraat 12 a 3`). Strictly, the "last number token" rule would give street
  `Kerkstraat 12` there, which is almost certainly wrong. Years (`Plein 1944 12`) are still fine.
- **Postcodes.** Matched after strip, upper case and whitespace collapse: NL `1234AB`, BE 4 digits,
  DE 5 digits. A `B-`/`D-` prefix is invalid, not stripped.
- **`to_domain_address(address, contact, *, country_code, role)`.** The service resolves the
  country code (core is pure) and the contact `{name, company, email, phone}`. The `si_` fields win
  once `si_street` or `si_house_number` is filled; then both are required and the number must be
  digits only. Every problem is prefixed `"<Role> address <name>: "`.
- **Combining problems.** `build_request` collects every problem. If any is a capability problem
  (country, route, option, multi-parcel), it raises `CapabilityError`, else `ShippingValidationError`.
  Both carry the full list in `details["violations"]`. `adapter.validate` runs only once our own
  checks pass, since it needs a valid `ShipmentRequest`; its violations are prefixed with the Shipment.
- **No HTTP during validation.** `build_request` instantiates the adapter with `http=None`.
- **Sides.** Sender = the account's `sender_address`, named after the account's company. Receiver =
  the delivery address. Name = contact full name, else the party. Company = the party when it differs.
  Email = contact → `delivery_contact_email` → address. Phone = contact mobile/phone → address. Returns
  (`si_is_return`) swap the sides, and the company side uses the account's `return_address` (which
  defaults to the sender address). INSURED takes `value_of_goods` as the insured value.
- **Hooks.** `Shipment.validate` checks drafts only and shows an orange warning, so incomplete
  drafts can be saved. `before_submit` is the hard check (`frappe.throw`, one list), then sets
  `si_reference = name`. Neither runs without `si_carrier_account`.
- **Defaults.** A new Shipment form gets `si_carrier_account` and `si_service_level` from Shipping
  Settings through `get_defaults`, only while **Enabled** is on.
- **Stale splits.** Address `validate`: when Address Line 1 or the country changes and the `si_`
  fields don't, the `si_` fields are cleared, so an old split never wins. Any such change resets
  `si_address_verified`; only **Check for shipping** sets it.
- **Permissions.** `install.ensure_permissions()` sets up Custom DocPerm for Shipment and adds rules
  only when missing, so admin changes survive migrate. Shipping User: read, write, create, submit,
  print, email, report, share. Shipping Manager adds cancel, delete and export. Amend stays off
  (story 08). Once Custom DocPerm exists for Shipment, it replaces the standard DocPerm for that
  DocType (standard Frappe behaviour; the Stock/System Manager rules are copied first). Shipping User
  gets `select` on Carrier Account so the Link works, without read. Shipping Parcel: read/print/report
  for both roles (+ export for the manager), `in_create`, no write.
- **Shipping Parcel.** `tracking_key` is `None` (not `""`) without a tracking number, so the unique
  index allows many such parcels.

**Consequences.** Story 05 calls `build_request` again before the label call and catches both error
types. Story 12 sets `si_is_return`/`si_return_against`. Addresses the parser rejects are fixed by
users through **Check for shipping**.

---

## ADR-007 — Label workflow and the External carrier (story 05, 2026-11-13)

**Context.** Story 05 turns a submitted Shipment into labels without ever paying twice or losing a
label. ADR-002 deferred some Shipment fields to this story, and the story leaves details open:
how "temporary" and "at most hourly" are stored, and what happens to errors it doesn't name.

**Decision.**
- **One new transition: `UNKNOWN → NOT_REQUESTED`.** It covers "the carrier has no such shipment"
  and **Mark as not created**. External and manual registration go `NOT_REQUESTED/FAILED →
  REQUESTED → LABELLED` in one transaction, so `NOT_REQUESTED → LABELLED` and `FAILED → LABELLED`
  stay forbidden. Staying in UNKNOWN while resolving only updates the other fields.
- **Three Shipment fields** (read-only, no_copy):
  - `si_label_error`: the plain-language reason for FAILED/UNKNOWN.
  - `si_label_requested_at`: drives "REQUESTED for more than 10 min" (not `modified`, which other
    writes change).
  - `si_label_next_attempt_at` (hidden, indexed): when the sweep next acts. It is set for a temporary
    FAILED (attempt × 10 min, until 5 attempts) and for an UNKNOWN that can still be resolved
    (10 min after the ambiguous call, then hourly). It is empty when nothing automatic is left, so
    the sweep leaves the record alone and a manual-resolution comment and notification happen once.
    Frappe compares a NULL datetime as the lowest date, so the sweep's due filters also require
    "is set".
- **Outcomes beyond the story's list.**
  - `CarrierServerError` (other 5xx, an unparseable 2xx, and story 06's "N labels for M parcels")
    and any unexpected exception *during or after* `create_labels` → **UNKNOWN**. Each can hide a
    created label.
  - `CarrierNotFoundError` → FAILED (configuration).
  - Every failure of the `reserve_tracking_numbers` step → temporary FAILED: no label can exist yet,
    and at worst a barcode is wasted.
  - Unexpected errors before any carrier call → FAILED, with the traceback in Shipping Log.
- **Persisting** happens in a savepoint. If storing fails (DB, file), the savepoint is rolled back,
  the Shipping Log rows of the call are kept, and the state is UNKNOWN: `find_by_reference` or the
  reserved numbers recover the labels. A label file is only attached when the parcel has none yet.
  Labels go through Frappe's File, which parses PDFs to reject JavaScript; a PDF it can't parse
  leads to UNKNOWN too.
- **Shipment core fields when LABELLED** (completes ADR-002):
  - `carrier` = the adapter's new optional `title` (`BaseAdapter.display_name()`, falling back to
    `code`).
  - `carrier_service` = the account's product-map code for (direction, customer country, service),
    else the service level.
  - `awb_number` and `tracking_url` come from the first parcel. The tracking URL is the label's,
    else `adapter.tracking_url` with the receiver's postcode.
  - `shipment_id` = `carrier_shipment_id`.
  - `status` = **Booked** (story 08 decides what a void sets).
  - `shipment_amount` is not written: `LabelResult` has no price.
- **Resolving.**
  - The row lock is never held during a carrier call: lock, check, commit, call, then lock and check
    again.
  - "Not found" while parcels with labels exist (a partial result) goes to manual resolution, never
    to NOT_REQUESTED.
  - Re-running with reserved numbers is allowed up to 5 attempts, then it goes to manual.
  - **Mark as not created** is refused while parcels with labels exist.
  - Labelling jobs and resolving jobs share the job id `si_label::<Shipment>`, so they never overlap
    in the queue.
- **Requests** are refused (a message, nothing changes) while shipping is disabled, before submit,
  without a Carrier Account, and outside NOT_REQUESTED/FAILED. The sweep does nothing while
  shipping is disabled.
- **External labels.**
  - Exactly one tracking number per Shipment parcel (rows × count), and one PDF each or none.
    Nothing is guessed.
  - The parcels keep the given `carrier_code`; `Shipment.carrier` is that carrier's title when it is
    registered.
  - Registering the same numbers again is a no-op. A number that belongs to another Shipment is
    refused.
  - Registration runs in the caller's transaction (no commit).
- **`create_shipment_from_delivery_note`** locks the Delivery Note row. Account and service default
  from Shipping Settings while **Enabled** is on. `pickup_date` is today, and
  `description_of_content` is the unique item names. Without parcels it uses one parcel with the
  items' total weight, which must be in kg; otherwise it refuses. Inserting and submitting check the
  caller's permissions.
- **Notifications** are desk Notification Logs (type Alert) for enabled users with **Notify Role**.
  For auth failures they are tied to `log_once`, so there is one per account per 6 h.
- **Manager-only actions** check the role explicitly. `frappe.only_for` lets everyone through while
  tests run, so the check couldn't be tested.

**Consequences.** Reserved numbers create Shipping Parcels with a tracking number before a label
exists: the poller (09) must skip parcels without a label. Story 11 replaces `services/events.emit`.
Story 08 adds the VOIDED path and must refuse `request_labels` on VOIDED (it already is). A carrier
adapter that sets `title` shows that name on the Shipment.

---

## ADR-008 — PostNL adapter, outbound labels (story 06, 2026-11-13)

**Context.** Story 06 asks us to verify PostNL's current v4 APIs before coding. The specs and pages are in
`docs/carriers/postnl/` (see `SOURCES.md`: live sandbox swagger plus the portal bundle dated 2026-04-11).
Several of the story's assumptions don't match the spec.

**Findings (the story's questions 1–9).**
1. **Auth is an API key, not OAuth 2.0.** Every v4 spec (Shipment, Barcode, Label, Confirm) declares only
   `securitySchemes.apikey` (`in: header`, `name: apikey`). There's no token URL, grant or scope.
   v4 also checks the API key **together with** `customerCode` + `customerNumber` (migration guide
   "Validation & error handling", step 1). A wrong pair is a 400, not a 401.
   Base URLs: sandbox `https://api-sandbox.postnl.nl`, production `https://api.postnl.nl`.
2. **One call.** `POST /shipment/delivery/v4/labelconfirm` (Shipment v4) assigns the barcode, returns the
   label and manifests (pre-announces) in one request. Label v4 (`/label`) and Confirm v4 (`/confirm`) are
   separate endpoints for split flows; we don't use them.
3. **Supplied barcodes: yes.** `items[].barcode` takes a 3S barcode. "To guarantee uniqueness of these barcodes
   the use of the Barcode v4 API is required" (Shipment v4 guidelines). `POST /shipment/delivery/v4/barcode`
   takes `{customerNumber, customerCode, numberOfBarcodes ≤ 100}` and returns `{barcodes: [...]}`. 3S covers
   domestic and EU parcels, so DE too. → `reserve_tracking_numbers = True`.
4. **Lookup by reference: not useful.** Shipping Status v2 can search by reference, but returns status and
   barcodes, not label PDFs, so it can't complete a `LabelResult`. With the flag on, `resolve_unknown`
   (ADR-007) would also stop re-sending the reserved barcodes. → `find_by_reference = False`.
5. **Cancel: none.** v4 has no cancel or void endpoint, and Barcode v4 says barcodes "cannot be retrieved,
   updated, cancelled". → `void = False` (story 08 decides what a void means for PostNL).
6. **Products.** v4 has no product codes. A shipment is `shipmentType` plus descriptive services:
   - **NL→NL, NL→BE** (`parcel`): `services.deliveryConfirmation = "signature"`, `services.statedAddressOnly`
     (no neighbour), `services.minimalAgeCheck = "18+"` (**NL only**), and `services.insuredValue`
     (increased liability, up to €5,000; includes signature).
   - **NL→DE** (Parcel EU): `internationalShipmentData.bundle` = `track_trace`, `insured` (up to €50) or
     `insured_plus` (up to €500). `receiver.type` (`consumer`/`business`) is required. Domestic services
     can't be combined with EU products, so DE has no signature, no-neighbour or age check.
   - What *our contract* allows is set per account in the product map (below), not in code.
7. **Label output.** `labelSettings = {outputType: "pdf", pageOrientation: "portrait", resolution: "200"}`.
   All three are required for domestic, and portrait is the default. v4 has **no paper-size parameter**.
   The response has `items[]`, one per parcel, each with `barcode` and `labels[]` (`label` base64,
   `labelType`, `outputType`). So multi-parcel gives one PDF per parcel. 200 dpi matches the 203 dpi VEVOR
   printer, and PostNL forbids scaling the output.
8. **Fields and limits.**
   - Address: structured `street`, `houseNumber`, `houseNumberAddition` (max 10). PostNL says never to send
     `addressLine` for the receiver. Max lengths are 35 for city, companyName, firstName and lastName, and 95
     for street.
   - Receiver: firstName/lastName are in the standard required fields. When a name can't be split, v4
     expects the whole name in `lastName` (migration guide).
   - Sender: needs `companyName` and `contact.email`.
   - BE: no extra receiver fields for standard delivery. DE: `receiver.type`. Email and mobile are mandatory
     only for delivery code, pickup or guaranteed services.
   - Units: weight in **grams** (integer), dimensions in mm.
   - Limits: parcels up to 31.5 kg (23 kg machinable), up to 50 items per shipment (multicollo, **NL/BE
     only**; "Multicollo shipments are not allowed for international shipments"), request body up to 200 KB.
9. **Rate limits and errors.**
   - No numeric limit is published. A 429 carries `{"message": "Too many requests. Rate limit exceeded!"}`
     and no documented `Retry-After`.
   - A 400 is RFC 9457: `{type, title, status, errors: {<field>: [<message>, ...]}, traceId}`. Only the
     *first* failing validation step is reported.
   - A 401 is `{message, http_status_code}`.
   - A 200 can carry `warnings[]` (non-blocking).

**Spec conflict (to check in the sandbox).** The Shipment v4 *guidelines* say labelconfirm covers basic
parcels and that "EU shipments … are not yet supported on this endpoint". The overview and the
international products page list Parcel EU for Shipment v4. We implement DE per the products page; the
sandbox acceptance run decides.

**Decision.**
- **`auth.py` builds `ApiKeyHeader("apikey", api_key)`** (story 03), not `OAuth2ClientCredentials`.
  `required_credentials = {api_key, customer_code, customer_number}`. The `apikey` header is redacted by
  key, and `api_key` is a Password field, so its value is also scrubbed (ADR-005).
- **Product map vocabulary.** `Carrier Product` holds descriptive PostNL v4 product tokens, joined with `+`
  when a service needs several:

  | Token | Request | Destinations |
  |---|---|---|
  | `standard` | `shipmentType: parcel`, no services | NL, BE |
  | `signature` | `services.deliveryConfirmation: signature` | NL, BE |
  | `stated_address_only` | `services.statedAddressOnly: true` | NL, BE |
  | `age_check_18` | `services.minimalAgeCheck: "18+"` | NL |
  | `insured` | `services.insuredValue` = the Shipment's insured value | NL, BE |
  | `eu_track_trace` | `internationalShipmentData.bundle: track_trace` | DE |
  | `eu_insured` | `bundle: insured` (≤ €50) | DE |
  | `eu_insured_plus` | `bundle: insured_plus` (≤ €500) | DE |

  The service and every option of the Shipment must have a row (OUTBOUND, country, service level), and
  their tokens are merged. A missing row, an unknown token, a token for another country, or two EU bundles
  → `CapabilityError` before any call. `validate()` reports the same problems, so they block submit. Which
  combinations PostNL accepts (e.g. signature + age check) is left to PostNL's 400.
- **Request.**
  - Receiver: name → `contact.lastName` (never split), company → `companyName`, the addition passed
    unchanged (`-3`, `bis`, BE `bus 3`).
  - Sender: the account's sender address with its email; `companyName` falls back to the name.
  - Each parcel is one `items[]` entry, in parcel order (PostNL treats the first as the multicollo parent),
    carrying the reserved barcode, weight in grams rounded **up**, dimensions in mm, and our reference in
    `customerReferences.shipmentReference`.
  - `handoverDate` is omitted (PostNL uses today).
- **Our own stricter checks** (`validate`):
  - weight > 0 and ≤ 31.5 kg per parcel;
  - at most 50 parcels for NL/BE and exactly 1 for DE;
  - sender email and company or name;
  - receiver email for **BE and DE** (the story's cross-border rule, stricter than PostNL's standard product);
  - insured value ≤ €5,000 (NL/BE) or ≤ the bundle's limit (DE);
  - PostNL's maximum field lengths, so the user sees them before the call;
  - mobile 7–17 characters when set.
- **Idempotency.** Barcodes are reserved and stored first (story 05). labelconfirm is sent with
  `idempotent=False` and a 60 s timeout, so an ambiguous outcome is UNKNOWN, never retried in-call.
  `resolve_unknown` re-sends the **same** barcodes. PostNL rejects a pre-announcement only once the barcode
  has an acceptance scan (changelog 2025-03-12), so re-announcing an unscanned barcode replaces the earlier
  one. Verify this in the sandbox. Barcode v4 calls are retried (`idempotent=True`): a retry can only waste
  a free barcode.
- **Response mapping.**
  - Items are matched to parcels by barcode when we supplied them, otherwise by order.
  - Fewer items than parcels, an unknown barcode, or an item without a label → `CarrierServerError`
    ("PostNL returned N labels for M parcels" and similar). The workflow then treats the outcome as UNKNOWN
    (ADR-007).
  - Per item, the label with `labelType` "Label" (case-insensitive) is used, else the only one. Base64 that
    doesn't decode, or content that doesn't start with `%PDF`, → `CarrierServerError`. Errors never carry
    label bytes.
  - `carrier_shipment_id` = the first (parent) barcode; `raw_reference` = PostNL's `traceId`.
  - `carrier_label_id` stays empty (v4 has no label ID).
- **Warnings** aren't mapped. The client logs every non-GET call to Shipping Log, so they are in its
  response text. The DE `partnerBarcode` isn't stored yet; story 09 (tracking) picks it up.
- **`parse_error`** turns the RFC 9457 `errors` map into `"<field>: <message>"`. Otherwise it uses `title`
  or `detail`, then `message`. A non-JSON body gives `[]`, so the client's generic violation applies.
- **Test connection** = one Barcode v4 call (`numberOfBarcodes: 1`). There is no token to fetch and no
  cheap GET on these APIs. The call proves the API key **and** the customer code/number pair, at the cost of
  one unused (free) barcode.
- **Track & trace URL:** `https://jouw.postnl.nl/track-and-trace/{barcode}-{country}-{postcode}`, with the
  postcode upper case and without spaces.
- **Fixtures** in `tests/fixtures/postnl/` are derived from the spec (no sandbox key available; the user
  decided). `SOURCES.md` says so.

**Consequences.**
- Overview §6.5 ("sandbox credentials … OAuth 2.0") is superseded: the sandbox needs an API key with
  Shipment v4 access, requested through PostNL support.
- Open sandbox checks for the acceptance run:
  - DE on labelconfirm;
  - the PDF page is 10x15 portrait;
  - re-announcing the same barcodes;
  - multicollo linking with supplied barcodes;
  - how the label prints `-3` / `bus 3` additions.
- Story 08 has no carrier-side void for PostNL. Story 09 maps `partnerBarcode` and needs Shipping Status
  "by reference" for the new S10 prefixes (changelog 2026-03-10).

---

## ADR-009 — Deleting Shipping Parcels (2026-11-14)

**Context.** ADR-006 made Shipping Parcel read-only for everyone, so test parcels and the parcels of
cancelled Shipments couldn't be removed. A Shipment can't be deleted while parcels link to it.

**Decision.** This supersedes the "no delete" part of ADR-006:
- **Shipping Manager** gets `delete` on Shipping Parcel. Shipping User still has no delete.
- `on_trash` allows the delete only when the parcel has no tracking number and no label (nothing exists
  at the carrier), or when its Shipment is cancelled.
- Otherwise it refuses. The label workflow depends on the parcel's reserved barcode, label and tracking
  number, and deleting them could lead to a second label or lose one that can't be recovered.
- Frappe deletes the attached label file with the parcel.

**Consequences.** Cleanup order: cancel the Shipment, delete its parcels, delete the Shipment. Deleting
never cancels or voids anything at the carrier (story 08).

---

## ADR-010 — Deleting Shipping Log rows (2026-11-14)

**Context.** Shipping Log was read-only in the desk (ADR-005), so only the daily retention job removed
rows. Testing against the sandbox leaves rows a manager wants to clear by hand.

**Decision.** **Shipping Manager** gets `delete` on Shipping Log; nobody else can read the log anyway.
There's no guard: no workflow reads old rows back, and `log_once` keeps its 6-hour window in Redis,
not in the log. Rows still can't be created or edited in the desk.

**Consequences.** A deleted row is gone for good: the redacted request/response of that call can't be
recovered. The retention job is unchanged.

---

## ADR-011 — Print runs (story 07, 2026-11-14)

**Context.** Story 07 merges label PDFs into one file for the VEVOR thermal printer, with an audit trail
of what was printed and by whom. It assumes "100x150 / 4x6" labels and leaves open how runs are
started, how failures surface, and how the later label-UX work (06a) prints.

**Verification.**
- `pypdf` 6.21.4 is pinned by Frappe (`apps/frappe/pyproject.toml`), so it's not a new dependency.
- The real PostNL sandbox label (story 06, SHIPMENT-00001) is **one page, 297.64 × 419.53 pt =
  105 × 148 mm**, no rotation. That is ISO **A6**, not 100 × 150 mm.

**Decision.**
- **`PDF_A6_PORTRAIT` means 105 × 148 mm**, checked at **±3 mm** on every page, after `/Rotate` is
  applied (a landscape page fails). The story's "100x150" would have rejected every PostNL label. The
  size table lives in `services/print_runs.py` next to `LabelFormat`.
- **Pages are copied unchanged** (`PdfWriter.append`): no scaling, rotation or re-rendering.
- **Company** of a parcel = the company of its Shipment's Carrier Account (also correct for returns,
  whose pickup side is the customer).
- **Order**: the parcels table order. With `include_return_labels`, each outbound parcel is followed
  by the parcels of return Shipments whose `si_return_against` is its Shipment (story 12 fills them).
- **Eligible parcel**: has a label file, `voided = 0`, `printed_at` empty for "Add all unprinted
  labels", and not in another **open** run (Draft or Ready), checked in `validate`. A run can't hold the
  same parcel twice.
- **Status**: `Draft → Ready | Failed` by Build, `Ready → Printed` by Mark as printed, `Failed → Ready`
  by building again. Only a Draft's parcels can change. Printed is final (reprints are story 08).
  Deleting a Draft, Ready or Failed run frees its parcels.
- **Failures don't throw.** A build that fails sets `Failed`, comments with each parcel and the reason,
  and returns `{ok: False, message}`. Throwing from a whitelisted call would roll back the Failed state
  and the comment.
- **Background builds**: more than 20 labels → `frappe.enqueue` with job id
  `si_print_run::<run>`, `deduplicate`, after commit.
- **Mark as printed** sets `printed_at`/`printed_by` on the run and on each parcel, and
  `print_count += 1` on each parcel. **Shipping Parcel gains `printed_by`** (Link User), because the story
  asks "by whom" per parcel.
- **Entry point for other screens** (06a): `print_runs.print_parcels(parcels)` reuses the open run with
  exactly those parcels, or creates one, builds it inline and returns `{ok, run, file_url, message}`. A
  parcel already in another open run is refused, with that run named.
- **Open label** on the parcel form opens the parcel's own private label file. It's a view, not a
  printed record: only a print run records printing.
- **Permissions**:
  - Shipping User: read, create and print every run; write and delete only their own runs (`if_owner`).
  - Shipping Manager: everything.
  - Build and Mark as printed need write permission on the run.
  - The merged file is private and attached to the run, so opening it needs read permission on the run.
- **Shipping Log rows never block a delete** (`ignore_links_on_delete` hook). A failed build writes a log
  row that refers to the run, and Frappe would otherwise refuse to delete that run, a Shipment or a
  Carrier Account with log rows. The row keeps the reference as plain text.

**Consequences.**
- Printing at 100% on 100 mm wide paper cuts about 2.5 mm off each side of an A6 label. The README
  tells operators to check a test print.
- Story 08 adds reprints (a printed parcel in a new run). Story 12 fills return parcels.
- Story 06a calls `print_parcels`.

---

## ADR-012 — Label UX: Ship with carrier, labels on the Shipment, shipping desk (story 06a, 2026-11-14)

**Context.** Users found the label flow too fragmented: Delivery Note, Shipment, a manual reload,
the Shipping Parcel list, the parcel form, then the PDF. Story 06a was
added after 06 and built on story 07's print runs. Agreed with the user: 07 first, then 06a. Delivery
Notes that never ship get a manual "No shipment needed" mark.

**Decision.**
- **One service module** (`services/desk.py`) for the ship flow, the Shipment's labels, printing and the
  desk rows. Its whitelisted actions check permission on their target.
- **Ship with carrier** reuses story 05's `create_shipment_from_delivery_note` (idempotent, row lock) with
  `submit=False`, then:
  - runs `label_problems` (the same check as `before_submit`) and submits in a savepoint;
  - when it can't submit, keeps the draft and **returns** the problems (not thrown, so the draft and its
    reason survive the request);
  - removes the draft's own orange warning from the message log, so the problems show once;
  - asks the carrier for the label only when `label_refusal` (new public alias of `_refusal`) allows it,
    and otherwise reports the reason.
- **Ship selected**: default parcels (the items' net weight in kg), each Delivery Note in its own
  savepoint, one result per note.
- **Per-box weight in the dialog** is rounded **up** to 0.1 kg. ERPNext stores Shipment Parcel weights
  with one decimal, and rounding half up could understate the weight (1.24 → 1.2).
- **Live result (B)**: the open Shipment form reloads on Frappe's realtime `doc_update` (the label job
  already sends it). A poll every 3 s for up to 2 minutes while REQUESTED covers a missing socket
  connection. FAILED and UNKNOWN show `si_label_error` as the form intro.
- **Labels on the Shipment (A)**: a "Labels" dashboard section from `get_shipment_labels`, plus **Print
  labels**, which runs `print_runs.print_parcels` with the unprinted, non-voided labels. Connections list
  Shipping Parcel through `override_doctype_dashboards`; ERPNext's Shipment has no dashboard of its own.
- **Shipping desk (G2)**: script report "Delivery Notes to Ship".
  - `ref_doctype` is Shipment: the Shipping roles have report rights there, not necessarily on Delivery
    Note.
  - Rows come from `frappe.get_list("Delivery Note")`, so the user's Delivery Note permissions still
    apply.
  - Status is computed per request, never stored, so it can't drift.
  - Each Delivery Note's active Shipment is its oldest non-cancelled one, the same rule as story 05.
  - Statuses: Not shipped, Shipment draft, Awaiting label (not requested or running), Label unknown,
    Label failed, Labelled not printed, Printed (every label printed), Label voided (story 08), Not
    required.
  - The default "To do" hides Printed, Not required and Label voided.
- **Shared dialogs** (`public/js/shipping_ui.bundle.js`, `app_include_js`, built with `bench build` so its
  URL is content-hashed and browsers never run a stale copy): Ship with carrier and the print
  dialog (Open PDF, Mark as printed), used by the Delivery Note form, the Shipment form and the report.
- **"No shipment needed"**: Delivery Note custom field `si_no_shipment_needed` (Check, read-only,
  `allow_on_submit`, `no_copy`). It's set only through `mark_no_shipment_needed`, which needs a Shipping
  role and read on the Delivery Note, so Shipping Users don't need write on Delivery Notes. A Delivery
  Note with an active Shipment can't be marked.

**Consequences.**
- Shipping Users need read access to Delivery Notes (as ADR-006 already says) to use Ship with carrier
  and the desk.
- Reprinting a printed label waits for story 08: Print skips printed labels.
- The default-parcel path in Python still sends the summed weight to ERPNext, which rounds it to one
  decimal.

---

## ADR-013 — Void and reprint (story 08, 2026-11-14)

**Context.** Story 08 voids labels that won't be used and reprints damaged ones, never reusing a tracking
number. It asks to check whether PostNL has a carrier-side void, and leaves open what a void does to the
core Shipment fields, how a new label is made for the same Delivery Notes, and how voids meet print runs.

**Verification (PostNL).**
- Shipment v4 and Barcode v4 have **no cancel or void endpoint** (ADR-008 §5). Barcode v4: barcodes "cannot
  be retrieved, updated, cancelled, or extended after generation" (`barcode-v4-guidelines.md`).
- Shipment v4: "Manifest data can expire before physical handover to PostNL" (`shipment-v4-guidelines.md`),
  so an announced parcel that is never handed over simply lapses.
- That PostNL **charges only scanned parcels** is not in the docs we have. It is the usual contract term, but
  must be confirmed with PostNL (added to the overview §6 checks). Until then a voided PostNL label is a local
  void only.

**Decision.**
- **Void** (`services/voiding.py`, `void_labels`):
  - Needs a Shipping role and write permission on the Shipment, and a reason.
  - Allowed only for a submitted, LABELLED Shipment whose non-voided parcels are all CREATED or
    PRE_ANNOUNCED. Checked before and again under the Shipment row lock.
  - Runs in the user's request, with the row lock held for the carrier voids: a void is a short, safe
    call, and the lock stops two voids running at once. If the request dies after a carrier void but before
    the commit, pressing Void again gets `CarrierNotFoundError`, which counts as voided.
  - Per parcel, in its own savepoint: `adapter.void` when the account's carrier has `void`; success or
    `CarrierNotFoundError` → `voided = 1`, status CANCELLED, `next_poll_at` cleared. Any other error leaves
    the parcel as it is. Without `void` (PostNL, External): **local void only**, with a comment to destroy the
    printed label. Every attempt writes a Shipping Log row (operation `label_void`) on the parcel.
  - All parcels voided → `si_label_status` VOIDED, `si_status` CANCELLED, core `status` back to
    **Submitted** (no carrier booking is left; Booked was set by the label). `awb_number`, `tracking_url`
    and `shipment_id` stay for the audit. Event `label_voided`.
  - Some parcels failed → the Shipment stays LABELLED, a comment lists them, and Void can be pressed again.
    Voided parcels are skipped, so it's idempotent.
  - Voided parcels leave every **open** print run. A Ready run goes back to Draft, because its merged PDF
    holds the voided label; the run gets a comment. `build` also refuses a voided parcel.
- **New label after a void: Duplicate for new label** (`duplicate_for_new_label`).
  - ERPNext refuses to save any Shipment (even a draft) whose Delivery Note is in another **submitted**
    Shipment (`get_other_shipment`). So Duplicate first **cancels the VOIDED Shipment** (user's choice),
    with `ignore_permissions`: Shipping Users have no cancel right, but a fully voided Shipment has nothing
    left to protect. It needs write permission on that Shipment and create permission on Shipment.
  - The copy (`frappe.copy_doc`) keeps addresses, contacts, parcels, Delivery Notes, account and service.
    `no_copy` clears the `si_` status fields, `si_reference` and ERPNext's carrier fields. It is inserted as
    a **draft**, so the user can fix the parcels before submitting; a past pickup date becomes today.
  - Both Shipments get a comment naming the other. The new one gets its own reference on submit, and voided
    parcels keep their unique `tracking_key`, so a tracking number can never be registered again.
  - Amend stays off (ADR-002/006): Duplicate is the only way.
- **Cancel guard** (`before_cancel` doc event): refused while the label status is REQUESTED, UNKNOWN or
  LABELLED, or a non-voided parcel has a label: "Void the labels first".
- **Reprint** (`reprint_label`): read permission on the parcel; refused for a voided parcel. It reads the
  **stored** PDF (the print-run reader, now public as `print_runs.read_label`) and never calls the carrier.
  It sets `printed_at`/`printed_by` (the last print, as print runs do), adds one to `print_count`, and
  comments with the user and time.
  - A missing or unreadable file **returns** `{ok: False, message}`, writes a Shipping Log row and notifies
    every Shipping Manager. Not thrown, so the log and the notification survive the request (as ADR-011).
- **Reprints in print runs**: Shipping Print Run gains **Reprint** (Check). In a Draft run a parcel that was
  printed before is refused unless Reprint is ticked; with it, the item's new read-only **Reprint** check is
  set. Mark as printed comments on each reprinted parcel. "Add all unprinted labels" is unchanged.
- **Notifications** (`log.notify`): the desk Notification Log helper moved from `labels` so both modules use
  it; labels still notifies the Notify Role, a missing label file the Shipping Managers.

**Consequences.**
- Story 09 must skip `voided = 1` parcels (their `next_poll_at` is empty).
- Story 11 turns `label_voided` into a real outbox event.
- Story 14's retention removes voided label files; until then they stay for the audit.
- A carrier that adds `void` later (DHL, phase 2) gets carrier-side voids without core changes.

---

## ADR-014 — Tracking: polling engine and PostNL status (story 09, 2026-11-14)

**Context.** Story 09 asks for a carrier-neutral polling engine, plus PostNL tracking on **Shipping Status
v4** only, verified against the current docs first (endpoints, batch size, "updated since", status codes),
with a note on whether v2 has been phased out. The specs are in `docs/carriers/postnl/` (`SOURCES.md`).

**Findings.**
1. **There is no Shipping Status v4.**
   - The portal bundle's v4 tree (`future-proof-api-s-v4/endpoints-v4/`) has barcode, confirm, labelling,
     locations, return, shipment and timeframe, but no status API.
   - Every likely v4 status path on the sandbox answers 404 (`/shipment/delivery/v4/status`,
     `/shipment/v4/status`, …).
   - PostNL BE's "updated APIs" page lists ShippingStatus v4 and Tracking Webhook v1 as "in development"
     and says to keep using the current ShippingStatus API.
   - The changelog announces no v2 phase-out. The latest relevant entry (2026-03-10) tells V4 users to
     use v2's "Reference method" for auto-generated S10 barcodes.
2. **Shippingstatus v2 is live** (`/shipment/v2/status/swagger.json`, API version V2) and uses the same
   `apikey` header as v4. It has four methods:
   - `GET /shipment/v2/status/barcode/{barcode}`: one barcode per call. `detail=true` adds
     `OldStatus[]` and `Event[]`.
   - `GET /shipment/v2/status/reference/{ref}`: needs customerCode and customerNumber.
   - `GET /shipment/v2/status/{customernumber}/updatedshipments`: every status change of the customer
     number in a window of at most 2 hours, up to 48 hours back.
   - `GET /shipment/v2/status/signature/{barcode}`.
   - There is **no batch-by-barcode call**.
   - An unknown barcode is a 200 with `Warnings` (code 16, "{0} not found.").
   - PostNL asks for "useful intervals, for relevant shipments only" and to stop polling after
     not-found or errors.
3. **Response.** `CompleteStatus.Shipment` has:
   - `Status` and `OldStatus[]`, each with `TimeStamp` (`dd-mm-yyyy HH:MM:SS`, no offset: Amsterdam
     time), `StatusCode`, `StatusDescription`, `PhaseCode` and `PhaseDescription`;
   - `Event[]`, each with `Code` (e.g. `J01`), `Description`, `LocationCode` (a depot number) and
     `TimeStamp`.
4. **Codes.** 23 status codes (1–23 without 10, plus 99 "not applicable") in phases 1 Collectie,
   2 Sortering, 3 Distributie and 4 Afgeleverd. About 290 event codes, each tied to one status code.
   - Some events point at codes missing from the status list, e.g. H16 → "27, Retour Onbestelbaar".
   - A parcel returned to the sender ends in status **11 "delivered"**, with event `J63` ("Return
     shipment delivered"), `I07` or `X24`.
5. **Partner barcode.** The status API has none. Parcel EU labels return `items[].partnerBarcode` in the
   Shipment v4 response (`shipment-v4.json`), and it can still change while the parcel is in the
   Netherlands.

**Sandbox check (2026-11-14, the dev site's PostNL sandbox account).** The account's v4 API key also
works for Shippingstatus v2, and four sandbox parcels (three Shipments, one of them multicollo) were
read. The real responses differ from the docs:
- **Timestamps have fractions of a second**: `14-11-2026 15:13:58.47`. They're parsed with and without.
- **Multicollo:** `CompleteStatus.Shipment` is a **list of every parcel** of the shipment, whichever
  barcode was asked, and not in parcel order. The entry is matched on `Barcode`; another parcel's status
  is never used. A single-parcel shipment is a plain object.
- **`OldStatus` and `Event` are objects** when there is one entry, lists when there are more.
- **Empty values are `{}`**, not null (`DestinationLocationCode`, `RouteCode`, the `Dimension` fields).
- **The current status is repeated in `OldStatus`**: each (code, time) is kept once.
- `Expectation` gives an ETA window (`ETAFrom`/`ETATo`). It isn't used.
- A real poll on dev (`poll_due`) moved all four parcels CREATED → PRE_ANNOUNCED (status code 1),
  set the Shipments' Parcel Status, stored one event per parcel and scheduled the next poll at +4h. No
  failures were logged. Sandbox parcels are never scanned, so later statuses can't be seen there; they
  are covered by the spec-derived fixtures.

**Decision** (the user chose v2 by barcode).
- **PostNL `tracking_pull = True` on Shippingstatus v2** (`carriers/postnl/tracking.py`).
  - One `GET /status/barcode/{barcode}?detail=true&language=EN` per tracking number: `idempotent=True`,
    retried by the client and throttled by the account's rate limiter.
  - A 404 or a not-found warning yields no events for that barcode; the parcel is polled again later.
    Auth, rate-limit, server and non-JSON errors fail the batch.
  - Everything v2-specific stays in `carriers/postnl/`, so moving to v4 when it ships touches nothing else.
- **Events come from the status codes** (`Status` + `OldStatus`), with raw code = the PostNL status
  code. `POSTNL_STATUS_MAP` (`mapping.py`) covers all 23 codes:

  | ParcelStatus | PostNL codes |
  |---|---|
  | PRE_ANNOUNCED | 1, 13 |
  | HANDED_OVER | 2, 3, 23 |
  | IN_TRANSIT | 5, 9, 20, 21 |
  | OUT_FOR_DELIVERY | 7 |
  | AVAILABLE_FOR_PICKUP | 12 |
  | DELIVERED | 11, 22 |
  | EXCEPTION | 4, 6, 8, 14–19 |
  | ignored | 99 |

- **Unknown codes.**
  - Phase 2 (sorting) → IN_TRANSIT, as the only clearly in-transit phase. Any other phase → EXCEPTION.
  - Each unknown code is reported once per 6h through `log_once("postnl_status", code)`.
  - Nothing crashes on an unknown code.
- **Returns to the sender.**
  - Events `I07`, `J63` and `X24` become RETURNED_TO_SENDER events of their own (raw code = event code,
    with the location code).
  - Once a "going back to the sender" event has occurred (H01…H52, K43, X22, Y16…Y47; `RETURN_EVENTS`),
    a later status 11/22 maps to RETURNED_TO_SENDER, not DELIVERED, so no false `delivered` event goes
    out.
  - For **return shipments** (story 12/13) a delivered return is a delivery to us; story 13 revisits
    this.
- **Timestamps.** PostNL's are read as Europe/Amsterdam (`zoneinfo`). Ingest stores them naive in the
  system timezone (`services.tracking`, the one conversion point).
- **Cross-border.** `ParcelLabel.partner_tracking_number` (new, optional) is filled from `partnerBarcode`
  and stored on the parcel when the label is created. Tracking events may carry one too (webhooks,
  other carriers), and the newest one wins.
- **Adapter notices (contract addition).**
  - Adapters are pure, so they can't log. `BaseAdapter.notices` collects `Notice(kind, key, message)`
    for unknown codes and skipped malformed entries.
  - The poller and the refresh call `log_once(kind, key)` for each one and clear the list.
- **Dedupe key** = sha256 of carrier, tracking number, raw code and occurred_at. The time is normalised
  to **UTC** ISO, so a poll and a webhook reporting the same event with different offsets collide.
- **Engine** (`core/schedule.py`, `services/tracking.py`):
  - `next_poll(status, labelled_at, now, attempts, *, max_days, voided)` follows the story's table.
    - The 08:00–22:00 window applies to CREATED/PRE_ANNOUNCED.
    - `attempts > 0` gives the failure back-off (30 min × attempts, at most 4h).
    - `labelled_at` is the parcel's creation.
    - The story's `last_event_at` argument was dropped: nothing in the table uses it.
  - `is_stalled`: HANDED_OVER/IN_TRANSIT/OUT_FOR_DELIVERY without an event for 72h. It only sets the
    `stalled` flag.
  - Ingest:
    - Locks the Shipment, then the parcel (the label and void lock order), in one savepoint.
    - Applies events in time order through `status.apply_event`.
    - Stores events dated more than 24h ahead, with a `log_once` warning, but they don't change the
      status.
    - Sets `last_event_at` to the newest stored non-future event, even one that changes nothing, so
      "stalled" means "no news".
    - Emits one outbox event per status change (`handed_over` … `returned_to_sender`).
    - Sets Shipment `si_status` with `db_set` and writes nothing else on the Shipment: core
      `tracking_status` stays unwritten (ADR-002), and so does core `status`, which stays Booked.
  - Poller:
    - Scheduler every 15 min → `poll_due` (`job_id="si_tracking_poll"`, deduplicated, `long` queue).
    - Selects parcels by: `next_poll_at` due, not voided, not final, a tracking number, a submitted
      Shipment, a Carrier Account that is enabled with `tracking_enabled`, an adapter with
      `tracking_pull`, and the parcel's carrier matching the account's.
    - Groups them by account into batches of `tracking_batch_size` and commits after each parcel.
  - First poll: set when the labels are stored (LABELLED). A patch schedules parcels labelled before
    this story.
- **Toggles.** Shipping Settings `tracking_enabled` (default **off**) gates the poller and the manual
  refresh. The Carrier Account's existing `tracking_enabled` (default on) lets one account opt out.
- **Manual refresh** (`refresh_tracking`): Shipping User or Manager, with read permission on the parcel
  or Shipment. At most once per 5 minutes per parcel (Redis `SET NX EX 300`); a parcel inside the
  window is skipped and the user is told. It runs synchronously: a button isn't a save, and the user
  wants the answer. Carrier errors become the translated Test-connection messages.

**Not used (follow-ups).**
- `updatedshipments` would save calls: one per 15-minute window instead of one per parcel. But it
  needs a per-account cursor and a new adapter method, and with 48h history a missed window loses
  data. Revisit if call volume becomes a problem.
- The by-reference lookup for auto-generated S10 barcodes: every phase 1 parcel carries a reserved 3S
  barcode (ADR-008), which the barcode method supports.
- Move to Shipping Status v4 / Tracking Webhook v1 when PostNL publishes them (story 10 depends on the
  webhook).

**Consequences.**
- Acceptance on the sandbox reaches PRE_ANNOUNCED only, because sandbox parcels are never scanned.
  Statuses after that are proven by the spec-derived fixtures (`SOURCES.md`) until the first production
  parcels.
- Sites installed before story 09 had no stored Tracking Batch Size, so Shipping Settings refused to
  save. The patch `set_tracking_batch_size` stores the default (50), but only where the settings were
  saved before. On settings that were never saved, one stored value would make Frappe drop every other
  field's default.
- Polling cost is one PostNL call per due parcel. With the table's intervals, an in-transit parcel costs
  about 12 calls a day.
- Story 10 calls `tracking.ingest(parcel, events, "webhook")`. Story 11 replaces the `emit` no-op.
  Story 14 reports `stalled` parcels.

**Addendum (2026-12-03): code 14 stays EXCEPTION.** About ten days after the label, a parcel PostNL
never received gets code 14, "pre-alerted, definitely not accepted". On the sandbox every parcel
gets it, because sandbox parcels are never scanned. The browser walkthrough showed four of them on the
tracking-problems card. The user chose to keep EXCEPTION over CANCELLED. In production, code 14 means a
parcel was forgotten or its label was never used, and a person has to act: hand the parcel over, or
void the label. CANCELLED would end tracking and hide a forgotten parcel. On the sandbox, these
EXCEPTIONs are expected noise.

## ADR-015 — Tracking webhooks: PostNL Tracking Webhook v1 not available, story 10 paused (story 10, 2026-11-14)

**Context.** Story 10 asks for a carrier-neutral webhook receiver plus a PostNL implementation on
**Tracking Webhook v1**. Before coding, it asks to verify whether the webhook is live and enabled, how a
subscription is registered, the payload format and how it authenticates. Its rule: a carrier webhook
that can't be authenticated stays disabled. Overview §6 item 3 asks the same of PostNL.

**Findings (checked 2026-11-14).**
1. **The developer portal documents no webhook.** The portal still serves the docs bundle
   `2026-04-11-portal.zip`, with the same sha256 `2b2de633…bc16` as in `docs/carriers/postnl/SOURCES.md`.
   Its v2 pages are dated 2026-11-04. Not one of its 1221 files documents a webhook; the only match is
   generic OpenAPI tooling text. The bundle has no ShippingStatus v4 either (ADR-014).
2. **The changelog** (https://developer.postnl.nl/operational-status/changelog/, entries up to
   29-09-2026) announces neither Tracking Webhook v1 nor ShippingStatus v4.
3. **The API landscape page** (https://developer.postnl.nl/integration-with-postnl/api-overview/api-landscape/)
   mentions only the "current Notification Platform and webhooks". It gives no version, registration
   steps or authentication.
4. **PostNL's Q&A "Renewed APIs and IT integrations"** (19-03-2026,
   https://www.postnl.nl/api/assets/blt43aa441bfc1e29f2/bltc95e471d26d81c25/69bbd1ec6489cb823a37ddcc/questions-and-answers-renewed-apis-and-it-integrations-eng-19032026.pdf):
   - §1.4: "The Track & Trace APIs will follow at the end of this year."
   - §1.8: "The new track & trace solutions are still in development. The migration is expected to take
     place towards the end of 2026."
   - The webhook is push ("You subscribe once and then receive updates automatically"). It goes with
     ShippingStatus API v4 (pull).
   - Both carry a new model of **about 25 statuses** (e.g. `READY_FOR_HANDOVER`) instead of the 200+ scan
     codes, and the APIs move to OAuth 2.0.
   - The Q&A says nothing about the payload, the subscription API or how the webhook authenticates.
5. **Sandbox.** Likely webhook paths (`/shipment/v1/webhook`, `/tracking/v1/webhook`, …) answer 404.

**Decision** (the user chose to pause the story).
- **No code for story 10 yet.** It can't be verified, and the story's rule keeps an unauthenticated
  push channel off.
  - PostNL keeps `tracking_push = False`.
  - Polling (ADR-014) stays the only tracking path.
  - The app has no `allow_guest` endpoint.
- Overview §6 item 3 (webhook availability and authentication) stays open.
- Story 11 depends on 05 and 09, not on 10, so it can go ahead.

**Consequences.**
- The acceptance "a sandbox status change appears within a minute" through the webhook can't be met
  yet. The fallback part already holds: every status change arrives through polling.
- The webhook (and ShippingStatus v4) will probably use the new ~25-status vocabulary, not the v2 status
  codes. `POSTNL_STATUS_MAP` will then need a second map in `carriers/postnl/`.
- **Resume** when PostNL publishes the Tracking Webhook v1 docs (a new portal bundle hash or a changelog
  entry), or when the account manager confirms availability and the authentication.

**Design notes for the resumption** (found while reviewing the code for this story):
- Read the token from `frappe.request.args`, not from `form_dict`: Frappe merges a JSON body into
  `form_dict`, so a body key `account` would override the query parameter.
- Return a werkzeug `Response(status=…)` for the empty-body 404/401/413: `frappe.handler.handle` passes a
  `Response` through unchanged. Frappe's own 429 from `rate_limit` has a body, but it echoes no input.
- `tracking.ingest` already resets `next_poll_at` to the schedule's value, so a webhook event pushes the
  next poll back without extra code.
- Look parcels up by `tracking_key` (`<carrier>:<number>`), only those of a Shipment on the token's
  Carrier Account, and skip voided parcels, so one account's token can't touch another's parcels.
- Add a Carrier Account toggle `webhook_enabled` (default off), allowed only when the adapter has
  `tracking_push`.
- Replay checks need the event time, which only the carrier knows. Add
  `webhook_timestamp(headers, body) -> datetime | None` to the contract (default None).
- To test "no DB writes in the request", assert `frappe.db.transaction_writes` is unchanged.
- The contract suite already exercises `verify_webhook`/`parse_webhook` for adapters with `tracking_push`.

---

## ADR-016 — Event outbox and consumer hook contract (story 11, 2026-11-14)

**Context.** Other apps (bol, Shopify, Zalando, …) must react to shipping events without this app
knowing them. Delivery has to be reliable (at-least-once per handler), isolated per handler and
visible when it fails. Stories 05, 08 and 09 already called a no-op `emit`.

**Decision.**
1. **Outbox.** `services.events.emit` inserts a **Shipping Event** (payload built by the pure
   `core/events.py::build_payload`) in the caller's transaction and never commits. Dispatch is queued
   after commit (`short` queue, job id `si_event::<event>`, deduplicated). The kwarg is
   `shipping_event`, because `event` is a parameter of `frappe.enqueue`. A payload that can't be built
   raises, so the caller's state change rolls back with it.
2. **One event per parcel.** `label_created` and `label_voided` are emitted for each parcel (in parcel
   order), like the tracking events. The payload's `parcel` and `tracking_number` are then always
   filled, and per-parcel ordering covers the label events too. `label_voided` goes out for every voided
   parcel once the Shipment reaches VOIDED, also for parcels voided by an earlier, partly failed call.
   Consumers that act once per Shipment key on `shipment`.
3. **`label_failed`** is emitted on every transition into FAILED, about the Shipment (`parcel: null`),
   with `will_retry`. The error text stays out of the payload because it can quote address data. An
   UNKNOWN outcome emits nothing: the label may exist.
4. **Deliveries.** One **Shipping Event Delivery** per (event, handler), unique on both columns, so
   creating the missing rows is idempotent. Handlers are resolved from the current hooks
   (`shipping_event_handlers[type] + ["*"]`, each once) at dispatch time. A stored path is imported
   only when the hooks still name it. Otherwise the delivery is Dead ("handler removed").
5. **Running a handler.** The delivery row is locked (`for_update`, `skip_locked`) and checked again.
   The handler runs in a savepoint with its own copy of the payload. On success the delivery becomes
   Done. On an exception the savepoint is rolled back (a full rollback if the handler broke the
   transaction), and the delivery becomes Failed with a backoff of 1m, 5m, 30m, 2h, then 6h. After 8
   attempts it is Dead. Every delivery is committed on its own. A row locked by another job counts as
   pending, which in normal operation gives exactly-once delivery.
6. **Ordering per (parcel, handler).** Dispatching an event dispatches every Pending event of its
   parcel, in `created_at, name` order. A delivery for handler H waits while an older event of the
   parcel has an unfinished delivery for H. A failing handler A never holds back handler B.
   Shipment-level events (`label_failed`) are not ordered.
7. **Noise.** Each failure is kept in `last_error` (traceback). The Shipping Log gets
   `event_handler` once per handler per 6h (`log_once`). A Dead delivery notifies the notify role once
   per handler per 6h (`event_dead`): a broken consumer doesn't flood anyone.
8. **No toggle** (an exception to the Definition of Done). Turning the outbox off would break its
   guarantee, and it does nothing until an app registers a handler: with none, events go straight to
   Dispatched. Dispatch and sweep are not gated on Shipping Settings.
9. **Sweep** every 5 minutes (`dispatch_pending`, one deduplicated job): every Pending event, once per
   parcel chain. It also catches events whose job was lost. **Housekeeping** (daily): Dispatched events
   older than 90 days whose deliveries are all Done are deleted with their deliveries. 90 days is a
   constant; story 14 owns retention settings. Events with a Dead delivery are kept.
10. **Desk.** Both DocTypes are read-only, readable by Shipping Manager only. On a delivery,
    **Retry** (Failed/Dead → Pending, attempts reset, event back to Pending, dispatch queued) and
    **Mark done** (reason required, kept as a comment) are Shipping Manager only.
11. `Shipping Event` is in `ignore_links_on_delete`: like a log row (ADR-011), an event never blocks
    deleting the Shipment or parcel it reports on.

**Consequences.** Consumers must be idempotent on `event["id"]`. A Shipment with N parcels gives N
`label_created` events. A consumer installed later receives only events that are still Pending, not
the history. The app references no consumer. The tests use an example handler module
(`tests/fake_consumer.py`) registered through patched hooks.

---

## ADR-017 — Return shipments and PostNL Return v4 (story 12, 2026-11-15)

**Context.** Story 12 adds return labels for parcels coming back from NL, BE or DE: on request, or "in the
box" with the outbound parcel. A return is a Shipment in the other direction, so the label workflow,
tracking, print runs and events are reused. Before coding, the story asks five questions about PostNL
Return v4. Sources: the portal bundle `2026-04-11-portal.zip` (same sha256 as in `SOURCES.md`), the live
sandbox swagger, and calls to the sandbox with the dev account (2026-11-15). Files are in
`docs/carriers/postnl/` (`return-v4*.md`, `return-v4.json`, `products-return-nl-be.md`).

**Findings.**
1. **Products and routes.** Return v4 is one call, `POST /shipment/delivery/v4/return/generate`, with the
   same `apikey` header. It creates the label and pre-announces the return together.
   - Routes: NL→NL, NL→BE, BE→BE, BE→NL (to a business reply number: NL only). In a return the consumer
     is the `sender` and the company is the `receiver`.
   - **No DE.** "International returns are not yet available in the Return v4 API". The sandbox answers a DE
     sender with a 400: "Provided services can not be mapped to a Product".
   - One parcel per return: "Multicollo shipments are unavailable. Each return label is valid for one
     parcel only".
   - Required: `receiver.address.companyName`, and the sender's `contact.lastName`, `email` and
     `mobileNumber`.
   - Which return products are on *our* contract is set per account in the product map (as in ADR-008),
     not in code. The dev sandbox account accepted both forms for NL and BE.
2. **Delivery forms**, through `labelSettings.printMethod`:
   - `consumerPrint` ("Single label") returns one PDF with `labelType: "Label"`. In the sandbox it is A6,
     297.64 × 419.53 pt, marked RETOURLABEL.
   - `retailPrint` ("Return with digital barcode", formerly Smart Return) returns the same A6 `Label`,
     plus a `PrintcodeLabel`: a 100 × 50 mm PDF (283.46 × 141.73 pt) whose only content is the barcode,
     e.g. `3SQHLZ633900070`. The customer shows this code at a PostNL point, where the label is printed.
     PostNL says to share only the code, and no earlier than 10 minutes after the call.
   - Neither response has an expiry date, a `traceId` or warnings. `outputType` is `"PDF"` in upper case.
   - **Spec conflict.** The swagger's `printMethod` description says "from BE only consumerPrint, from NL
     only retailPrint". The products page offers both everywhere, and the sandbox accepted all four
     combinations. We follow the products page and the sandbox. Production may restrict this per contract.
3. **Label in the box** is not part of Return v4. It is an option on the outbound Shipment v4 call:
   `returnOptions.returnBarcode` (from Barcode v4) plus `returnOptions.returnAddress`. The return barcode
   is linked to the outbound barcode, and the return period starts at delivery.
   - It would give a separate return tracking number. But the sandbox's labelconfirm rejects the field:
     "$.returnOptions, property is unknown or the value is invalid".
   - It would also tie the return to the outbound call, so a bad return address would fail the outbound
     label.
   - **The user chose the two-call approach**, which the story also asks for: the outbound label, then a
     follow-up job that creates a Return v4 label.
4. **Billing**: the docs don't say whether a return label is charged when it's created or when it's first
   scanned. To be confirmed with PostNL (overview §6.2, like ADR-013's question about unused outbound
   labels). This matters for in-the-box: every outbound parcel gets a return label.
5. **Expiry.**
   - Return v4: `returnOptions.domestic.returnPeriod`, counted from the pre-announcement (the call). The
     swagger allows "20" or "35"; the products page says 35 days standard and 100 on request.
   - Label in the box would count from delivery.
   - We send 35 and store `today + 35 days` (Amsterdam date) as the parcel's `return_expires_on`.

**Sandbox check (2026-11-15).** Seven calls on the dev account: NL and BE × consumerPrint/retailPrint (all
200), DE (400), one barcode from Barcode v4 sent twice (200 both times, same barcode), and labelconfirm
with `returnOptions` (400). So re-sending a reserved barcode is safe for returns. The responses were
stored outside the repo; the fixtures `return_*.json` copy their shape with the test values (`DEVC`
barcodes, tiny PDFs).

**Decision.**
- **Model.** A return is a Shipment with `si_is_return = 1`, `si_return_against` = the original, and
  `si_return_mode` (new Select: `On request` / `In the box`, blank on outbound Shipments).
  - Pickup side: the customer (the original's delivery party, address and contact).
  - Delivery side: the Company, at the account's `return_address` (falling back to `sender_address`).
  - `build_request` now reads a return's customer from the **pickup** fields; ADR-006 read it from the
    delivery fields.
  - Carrier Account gains `return_mode_default` (`None` (default) / `On request` / `In the box`). Its
    `return_address` must now belong to the company, because ERPNext refuses a Shipment whose delivery
    address isn't the delivery party's.
  - Shipping Parcel gains `return_code_file`, PostNL's PrintcodeLabel, stored as a private file. Story 13
    needs it to send the code, and PostNL can't give it again.
  - `ParcelLabel` gains the optional `return_code_label` (bytes).
- **PostNL** (`carriers/postnl/returns.py`).
  - Capabilities: `directions = {OUTBOUND, RETURN}`, `return_in_box = True` (a Return v4 label printed
    with the outbound one).
  - RETURN product-map rows are keyed on the **customer's (origin) country**. Tokens: `return_label`
    (consumerPrint) and `return_code` (retailPrint), for NL and BE. Outbound tokens are refused on RETURN
    rows and the other way round.
  - `available_services(direction=RETURN)`: origin in {NL, BE}, destination in {NL, BE}.
  - `validate` for returns: one parcel, at most 31.5 kg, the sender's email and mobile, the receiver's
    company, and PostNL's field lengths.
  - Barcodes are reserved first, as for outbound. Return v4 is called with `idempotent=False` and 60 s.
  - The response must have exactly one item, with the reserved barcode. `return_code` = the barcode and
    `return_code_label` = the PrintcodeLabel, for retailPrint only.
- **Service** (`services/returns.py`). Public API: `create_return(original, *, parcels=None, reason=None)`,
  plus a keyword `mode` (default `On request`).
  - Needs write permission on the original. The original must be submitted, LABELLED and not a return.
  - Idempotent: an open return (submitted, label not VOIDED) is returned; if it's NOT_REQUESTED or FAILED,
    its label is requested again.
  - No return product for the customer's country → `CapabilityError` with the story's exact text. The
    country is given as its ISO code.
  - Default parcel: one, with the original's first parcel weight and dimensions.
  - Value of goods, contents and the account are copied, the service is STANDARD, and the pickup date is
    today.
  - Inserted and submitted (`before_submit` runs the label checks), the reason is commented on both
    Shipments, then `request_labels`.
- **Fallback** `register_customer_return(original, *, carrier_code, tracking_numbers, parcels, reason)`.
  - Creates the return **without a Carrier Account**, so `before_submit` skips the carrier check and no
    label is requested.
  - Then `register_external_label`. Refused while a return with a carrier label is open.
- **In the box.**
  - When an outbound Shipment becomes LABELLED, `labels._persist` calls
    `returns.queue_in_the_box_return`. It queues `create_in_the_box_return` (job id `si_return::<name>`,
    deduplicated, after commit) when:
    - the account's `return_mode_default` is `In the box`;
    - the adapter has `return_in_box`;
    - the account has a return product for the customer's country.
  - Otherwise it comments why (e.g. DE), and the outbound label is unaffected.
  - The job runs `create_return` without the user permission check, inside a savepoint. On failure it
    rolls back to the savepoint, writes a Shipping Log row (`return_in_the_box`) and comments on the
    outbound Shipment. The outbound `si_label_status` never changes.
  - A failure in the return's own label job is commented on the original too.
  - **Retry return label** (outbound form) appears while the mode is In the box and no return is
    REQUESTED/LABELLED/UNKNOWN. It calls `create_return`, which requests a failed return's label again
    instead of creating a second return.
- **Events.** `_persist` emits `return_label_created` instead of `label_created` for a return. For a return,
  the payload's `delivery_notes` are the original's (a return has no Delivery Notes of its own, and
  consumers need them to find the order).
- **Print runs** (ADR-011) add only returns with `si_return_mode = In the box` after their outbound labels.
  On-request returns go to the customer (story 13).
- **Desk.** On a labelled outbound Shipment, Return → **Create return** opens a dialog for the weight and
  a reason. When there is no return product, the dialog offers **Register the customer's return** (carrier
  code and tracking number).
  - The whitelisted actions need a Shipping role, create permission on Shipment, and write permission on
    the original.
  - The return address is rendered without a read check, because Shipping Users can't read the account's
    address.

**Consequences.**
- Overview §6.2 (return labels from BE/DE and their billing) is answered for routes (NL and BE yes, DE no)
  but still open for billing.
- Story 13 sends `return_code_file` (or the code) for `return_code` returns, never the full label, and
  not before 10 minutes after creation. It sends the label PDF for `return_label` returns.
- Story 13 maps return tracking. A delivered return parcel is a delivery to us; story 13 emits
  `return_in_transit` and `return_delivered` for it.
- With in-the-box on, every outbound parcel to NL/BE gets a pre-announced return label. Until the billing
  is confirmed, keep it off in production.
- Printing right after **Ship with carrier** may miss the return label, because a follow-up job makes it.
  Once the outbound label is printed, runs no longer pick up its return. Print it from the return
  Shipment (**Print labels**) instead.

---

## ADR-018 — Return label delivery and inbound return tracking (story 13, 2026-11-15)

**Context.** Story 13 emails the customer the return label (or return code) exactly once, automatically
for on-request returns through an internal outbox handler, and tracks return parcels until they arrive,
emitting `return_in_transit` and `return_delivered` instead of the outbound types. Before coding, it asks
to verify PostNL's return-specific tracking codes. The email side was checked against Frappe 15.126.1.

**Findings.**
1. **PostNL return codes** (`shippingstatus-v2-tt-status-codes.md`; same bundle and sha256 as in `SOURCES.md`):
   - `A10` "Sender has generated return label" (status 1), `X81` "Return shipment received in country of
     destination" (status 1), `X20`/`X21` "Return shipment received in distribution centre (abroad)"
     (status 5). Their status codes already map (PRE_ANNOUNCED, IN_TRANSIT), so nothing changes for them.
   - `J63` "Return shipment delivered", `I07` "Return shipment sorted, will be transferred to sender" and
     `X24` (status 11). ADR-014 maps them, and a later status 11, to RETURNED_TO_SENDER, which is right for
     an outbound parcel. On a Return v4 parcel the "sender" is the webshop, so they are **the arrival with
     us**.
   - The "going back" codes (`H01`…`H52`, `K43`, `X22`, `Y16`…`Y47`) followed by status 11 still mean that a
     parcel went back to whoever sent it. For a return parcel that's the customer.
   - Sandbox parcels are never scanned (ADR-014), so this comes from the spec only. The fixture
     `status_return_delivered.json` follows it.
2. **The adapter doesn't know a parcel's direction.** A barcode doesn't show it, and a future webhook
   (story 10) won't either.
3. **Frappe 15.126.1 drops content attachments from queued email.** `QueueBuilder.get_attachments` stores
   only `fid`, `file_url` and print-format attachments in the Email Queue. A `{"fname", "fcontent"}`
   attachment of a queued `frappe.sendmail` is silently lost. A `fid` is resolved at send time
   (`SendMailContext.attachments` → `File.get_content()`) and embedded in the MIME message.
4. **`reference_doctype`/`reference_name` alone don't show the email on the form.** The timeline shows
   Communications. Frappe's own `communication.email._make` inserts a Communication and passes
   `communication=` to `frappe.sendmail`.
5. **Frappe's Jinja leaves an unknown name as written** (`{{ value_of_goods }}` stays literal). A template
   can't reach data the context doesn't hold.
6. **PostNL's 10-minute rule** (ADR-017): share a return code no earlier than 10 minutes after the Return v4
   call. The outbox runs the handler right after `return_label_created`.

**Decision.**
- **Return meaning on the event.** `TrackingEvent.return_status` (optional) is the status when the parcel is
  a return coming to us, set only when it differs. PostNL sets it to DELIVERED for status 11/22 and for
  `J63`/`I07`/`X24`, unless a going-back event came first (`mapping.GOING_BACK_EVENTS`). Ingest uses it for
  parcels with `is_return = 1` before storing and applying the event, so the stored status is the applied
  one. A webhook adapter fills the same field, so story 10 needs nothing extra.
- **Return events** (`services/tracking.py`). For a return parcel, the first change into HANDED_OVER,
  IN_TRANSIT, OUT_FOR_DELIVERY, AVAILABLE_FOR_PICKUP or DELIVERED emits `return_in_transit`, once per parcel:
  it isn't emitted when a Shipping Event of that type exists for the parcel. A parcel whose first news is
  the arrival gets `return_in_transit` too. DELIVERED emits `return_delivered`. No outbound type is emitted
  for a return.
- **Polling unused returns.** `next_poll(..., expires_on)`: a parcel still CREATED/PRE_ANNOUNCED after the
  day of its `return_expires_on` is no longer polled. `tracking_max_days` still applies, so polling stops
  at whichever comes first. `is_stalled` only concerns moving statuses, so an unused label is never stalled.
- **The email** (`services/return_delivery.py`, public `send_return_label(return_shipment, *, to, resend)`):
  - Recipient: `to`, else the original Shipment's `delivery_contact_email`, its Contact's `email_id`, then
    its Address's `email_id`. Exactly one address, checked with `validate_email_address`.
  - Context: `customer_name`, `shipment`, `original_shipment`, `return_code`, `expires_on`, `carrier`. The
    drop-off instructions are the template's own text.
  - Attachments: per parcel, its `return_code_file` when the carrier gave a code, else its `label_file`, as
    `{"fid": <private File>}` (finding 3). Following ADR-017, a code goes without the full label. A File that
    isn't private is refused.
  - A Communication on the return Shipment, then `frappe.sendmail(..., reference_doctype="Shipment",
    reference_name, communication)`. Both run in a savepoint. When queueing fails, both are rolled back,
    the Shipment gets a comment, `log_once("return_email", shipment)` logs it, and `ReturnEmailError` is
    raised.
  - `si_return_email_sent_at` / `si_return_email_to` (new, read-only, no_copy) are set only after queueing.
    Once they're set, a send is refused unless `resend` is true, and a resend is commented.
  - Refused with a translated message, nothing sent: not a labelled return, already sent, an expired label
    (`return_expires_on` before today; void and create a new return label), a code not shareable yet, no
    template.
- **10-minute rule.** `Capabilities.return_code_delay` (default 0; PostNL 10 minutes) is counted from the
  creation of the `return_code_file` File.
- **Outbox deferral** (a story-11 contract addition; the user's choice). A handler may raise
  `core.events.DeliverLater(at)`. The delivery stays **Pending** with `next_attempt_at = at`, no attempt is
  counted and nothing is logged. `_deliver` skips a delivery whose `next_attempt_at` is in the future
  whether it is Pending or Failed, and the 5-minute sweep delivers it. Newer events of that parcel wait for
  that handler, as for any unfinished delivery.
- **The internal handler** `on_return_label_created`, registered in this app's own
  `shipping_event_handlers`:
  - It only acts for submitted, LABELLED, On request returns that haven't been sent. Each parcel has an
    event, and the first one sends.
  - A code that isn't shareable yet → `DeliverLater`.
  - `ReturnEmailError` → it returns, because the failure is already commented and logged and the user
    retries with **Retry email**.
  - Other validation problems (no address, no template) → a comment, then it returns.
  - Anything else raises and is retried by the outbox like any consumer.
- **Template.** The user chose to seed one. `install.ensure_return_email_template` (after_install,
  after_migrate):
  - It creates **Shipping Return Label** when it is missing and never changes it afterwards.
  - It sets it in saved Shipping Settings only when it has just created it, so a field that was cleared
    on purpose stays empty.
  - Never-saved settings are left alone, as in ADR-014: the field default names the template. While the
    template field is empty, nothing is emailed; this is the feature's off switch.
  - New fields: Shipping Settings `return_email_template` (Link Email Template) and `return_email_sender`
    (Link Email Account; empty uses the default outgoing account). An account that can't send counts as a
    queue failure.
- **Desk** (return Shipment, Shipping User/Manager with write permission). Under Return:
  - **Send return label** (in the box);
  - **Retry email** (on request, not sent);
  - **Resend return label** (sent; a dialog with the address and a confirmation).

  When something blocks sending, the form shows why instead. The desk action returns
  `{ok: False, message}` on a queue failure instead of raising, so the request keeps the comment and the
  log.

**Consequences.**
- No `allow_guest` endpoint and no public URL: the PDF reaches the customer only as an attachment.
- Send-time SMTP failures happen after queueing. They show on the Email Queue and the Communication, not
  as a Retry email; `si_return_email_sent_at` means "queued".
- Consumer apps can use `DeliverLater`. The sweep runs every 5 minutes, so a deferred delivery can run up
  to 5 minutes after `at`.
- Acceptance on the sandbox (a real email with a working label) needs an outgoing Email Account and RETURN
  product rows on dev. These aren't set up yet (story 12's open items).

---

## ADR-019 — Monitoring, retention, smoke test and hardening (story 14, 2026-11-15)

**Context.** Story 14 makes problems reach a person without anyone reading logs, deletes label files and old
records, adds a live smoke test against the sandbox, and closes the hardening checklist before go-live
(`docs/usage/11-cutover.md`). Checked against Frappe 15.126.1 and the PostNL docs in `docs/carriers/postnl/`.

**Findings.**
1. **Notification Log of type Alert never emails** here: Frappe's `notification_skip_email_types = ["Alert"]`.
   The existing `log.notify` was desk-only, so "system notification + email" needs an explicit email.
2. **Standard number cards aren't synced from files.** `frappe.model.sync.IMPORTABLE_DOCTYPES` covers
   `workspace` but not `number_card`. Workspaces are synced from `shipping/workspace/`.
3. **Number Card permissions** (type Custom): a card is visible only when its `document_type` is readable.
4. **Uninstall** (`installer.remove_app`) deletes every record linked to the app's modules, including
   Custom Fields with `module` set. Custom DocPerms aren't linked to a module.
5. **Scheduled jobs** are already deduplicated by Frappe (`scheduled_job::<method>` job id). Our sweeps also
   enqueue their work with deterministic `job_id` + `deduplicate=True`.
6. **There is no restore hook** in Frappe (`bench restore` runs no app code that could tell a copy from
   the original).
7. **PostNL rate limit.** No numeric limit is published (ADR-008 §9): a 429 carries no `Retry-After`. The
   per-account default stays 60 calls/minute. A label is 2 calls (Barcode + Shipment/Return), so 200
   labels are about 400 calls, or 7 minutes at 60/minute.

**Decisions.**
- **Own rate limiter waits.** Before, `RateLimiter` refused at once and the label went FAILED (temporary),
  so a 200-shipment bulk run left about 50 Shipments FAILED after 5 attempts. `CarrierHttpClient` now
  sleeps until the next window (`retry_after`, at most 60 s) and tries again, up to `MAX_RETRIES`. Nothing
  was sent, so this is safe for label calls too. A load test runs 200 Shipments through the bulk action
  with the real client and limiter: all LABELLED, 200 unique barcodes, never more than the limit per
  minute, and a second click labels nothing.
- **Checks** (`services/monitoring.py`) are defined once and used by the five number cards and the digest.
  "Stalled or EXCEPTION" is an OR, which list filters can't express, so its card filters on the parcel
  names.
  - "Not printed" counts outbound parcels only, because on-request return labels are emailed, never
    printed. It also counts only parcels still CREATED / PRE_ANNOUNCED: one the carrier scanned was
    printed somehow.
- **Number cards** are created and kept up to date by `install.ensure_number_cards` (after_install,
  after_migrate). They are `is_standard = 0`, so developer mode doesn't export them, and `module =
  Shipping`, so uninstall removes them.
- **Digest** (cron `15 8 * * *`, system time zone): sent only when a count is above zero or an account had a
  `CarrierAuthError` in the last 24 h. It contains document names, statuses and operations only.
  `si_label_error` and carrier messages are never copied, because they can quote an address.
- **Immediate alerts** = Notification Log (Alert) + `frappe.sendmail` to the notify role's users.
  - Kinds: `auth_error`, `delivery_dead`, `label_unknown`.
  - Throttle: Redis `SET NX EX 3600` per kind; when Redis is down, the alert is sent anyway.
  - An email failure is logged (`alert_email`) and never breaks the job that raised the alert.
  - They replace the desk-only notifications for auth failures (labels, tracking) and Dead deliveries.
    `log_once` logging is unchanged. "Check the carrier portal" (manual resolution) still notifies as
    before.
- **Health**: Carrier Account gets a read-only `last_poll_at`, set (without touching `modified`) after each
  successful poll batch. The last label comes from the parcels. The last webhook shows "not available"
  while no carrier has `tracking_push`.
- **Retention** (`services/retention.py`, daily, replaces the two daily hooks). Each record is deleted in
  its own savepoint and committed; a failure is logged and retried by the next run.
  - Files of final shipments' parcels, aged from `coalesce(delivered_at, last_event_at, creation)`.
  - Expired, unused in-the-box return labels.
  - Merged print-run PDFs: they hold the same labels (overview §3.2).
  - Logs and events, by the existing rules.

  One Shipping Log row `retention` holds the counts (JSON) only.
- **Smoke test** (`shipping/smoke.py`): carrier-neutral (capabilities and product map decide), Sandbox only,
  Shipping Manager or Administrator. It uses `accounts.test_connection` for the token step and the address
  helpers of `services/requests.py`. It writes no Shipment, parcel or File; the PDFs go to a temp folder.
- **Webhook items** (digest "webhook silence", health "last webhook", smoke "signature self-test") are
  SKIP / not available until story 10 resumes (ADR-015).
- **Uninstall:** custom fields carry `module = Shipping`. `before_uninstall` removes the shipping roles'
  Custom DocPerms on Shipment.
- **Restored copy:** a documented step, `install.prepare_restored_copy`. It switches `enabled` off, disables
  Production accounts, replaces webhook secrets and drops cached tokens.
- **`events.sweep`** got the `enabled` guard, the only scheduled job without one. A test calls every
  scheduled job of the app with `enabled = 0` and asserts nothing is queued, deleted or emailed.

**Consequences.**
- A label job can now wait up to about 3 minutes for the rate limit, which blocks a worker. That is the
  intended throttle.
- Several alerts of one kind within an hour produce one email. The cards and the next digest list the rest.
- After retention, a final shipment's label can't be reprinted. Its tracking number and events stay.
- Nothing stops a copy whose `prepare_restored_copy` was forgotten: the go-live doc makes it a checklist
  step.
