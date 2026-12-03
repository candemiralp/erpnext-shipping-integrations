# For developers

Design: [ADR-001](../decisions.md#adr-001--app-boundary-module-and-extension-points-story-01-2026-11-13), [ADR-004](../decisions.md#adr-004--domain-model-status-machine-and-adapter-contract-story-02-2026-11-13), [ADR-016](../decisions.md#adr-016--event-outbox-and-consumer-hook-contract-story-11-2026-11-14).

## Boundary

This app depends **only on ERPNext** (`required_apps = ["erpnext"]`). It never imports
from or mentions marketplace or e-commerce apps. Other apps integrate with it only
through the extension hooks below. Carrier-specific code stays in
`shipping/carriers/<code>/`.

It cannot be installed next to `erpnext_shipping`. Both apps write the same Shipment
fields, so installing or migrating fails with a clear message if it is present ([ADR-003](../decisions.md#adr-003--incompatible-with-erpnext_shipping-story-01-2026-11-13)).

## Extension hooks

Other apps declare these in their `hooks.py`. This app resolves code to run only from
these hooks, never from strings stored in the database.

| Hook | Purpose | Design |
|---|---|---|
| `shipping_carriers` | register carrier adapters | [ADR-004](../decisions.md#adr-004--domain-model-status-machine-and-adapter-contract-story-02-2026-11-13) |
| `shipping_event_handlers` | subscribe to shipping events (outbox) | [ADR-016](../decisions.md#adr-016--event-outbox-and-consumer-hook-contract-story-11-2026-11-14) |

This app registers two carriers itself: `external` (labels made elsewhere) and `postnl` ([PostNL and other carriers](04-carriers.md)).
It registers no event handlers.

## Subscribing to shipping events

A consumer app adds this to **its own** `hooks.py`:

```python
shipping_event_handlers = {
    "label_created": ["consumer_app.shipping_hooks.on_label_created"],
    "handed_over":   ["consumer_app.shipping_hooks.on_handed_over"],
    "*":             ["consumer_app.shipping_hooks.on_any"],   # optional wildcard: every type
}
```

A handler receives one argument, `event: dict`, **schema version 1**:

```json
{
  "schema": 1,
  "id": "SE-2026-000123",
  "type": "label_created",
  "occurred_at": "2026-11-14T09:12:00+01:00",
  "shipment": "SHIP-0001",
  "is_return": false,
  "return_against": null,
  "parcel": "SP-00042",
  "carrier": "postnl",
  "tracking_number": "3SABCD1234567",
  "tracking_url": "https://...",
  "status": "PRE_ANNOUNCED",
  "references": {"delivery_notes": ["DN-0007"], "si_reference": "SHIP-0001"}
}
```

- **Types (phase 1):** `label_created`, `label_failed`, `label_voided`, `handed_over`, `in_transit`,
  `out_for_delivery`, `available_for_pickup`, `delivered`, `exception`, `returned_to_sender`, and for
  returns `return_label_created`, `return_in_transit`, `return_delivered`.
- `label_created` and `label_voided` come **once per parcel**, as do the tracking types. A Shipment with
  three parcels gives three `label_created` events. Key on `shipment` if you act once per Shipment.
  `label_failed` is about the Shipment (`parcel` is `null`). It comes after every failed label attempt,
  with `"will_retry": true` while the app retries automatically. `label_voided` has `"reason"`.
- `occurred_at` is when the state changed in ERPNext, in the system timezone. `status` is the parcel's
  canonical status (the Shipment's for `label_failed`).
- The payload has no addresses or names, only references, tracking data and status. Look up what you
  need with your own permissions.
- For a return (`is_return: true`), `return_against` is the original Shipment and
  `references.delivery_notes` are the **original's** Delivery Notes (a return has none of its own).
- A return parcel emits only the return types: `return_label_created` (label made),
  `return_in_transit` (once, on its first movement at the carrier, also when the first news is the
  arrival) and `return_delivered` (arrived back with us). No outbound tracking types are emitted for it.
  **The shipping app stops at `return_delivered`**: it records the status and emits the event. Sales
  Returns, restocking, credit notes and marketplace refunds are done in ERPNext or by consumer apps that
  subscribe to `return_delivered`.
- **Versioning.** Fields may be added within schema 1 (such as `will_retry` and `reason`). Removing or
  renaming a field needs schema 2.

Rules for handlers:
- **Be idempotent, keyed on `event["id"]`.** Delivery is at-least-once.
- **Don't call back into the label workflow synchronously.** Queue your own job if you need to.
- **Raise to be retried.** An exception means "retry me later", and returning normally means "done".
  Don't commit or roll back yourself: your handler runs in a savepoint, and what it wrote is rolled
  back when it raises.
- **Not yet?** Raise `shipping_integrations.shipping.core.events.DeliverLater(at)` (a naive datetime in
  the system timezone). The delivery stays Pending until `at`: no attempt is counted and nothing is
  logged. Newer events of the parcel wait for it, as for a retry.
- Handlers run as the background job user (Administrator). Check permissions yourself for anything
  user-facing.
- Each handler is delivered separately. A failing handler never affects shipping or other handlers.
  Events of one parcel reach each handler in the order they happened. While your handler is retrying
  an older event of a parcel, newer events of that parcel wait for you.
- Only the hooks decide what runs. When your app is uninstalled, its pending deliveries become
  **Dead** ("handler removed") and are never imported from the stored path.

## Label API

`shipping_integrations.shipping.services.labels` is the stable entry point. Nothing else in the
workflow is public.

```python
from shipping_integrations.shipping.services import labels

name = labels.create_shipment_from_delivery_note(
    "MAT-DN-2026-00012",
    account=None,        # default: Shipping Settings → Default Account (while Enabled)
    service=None,        # default: Shipping Settings → Default Service Level, else STANDARD
    parcels=[{"weight": 1.2, "count": 1, "length": 30, "width": 20, "height": 10}],  # kg / cm
    submit=True,
)
labels.request_labels(name)    # queues the label job; safe to call repeatedly

labels.register_external_label(
    name,
    carrier_code="postnl",       # the carrier that made the label (used for tracking, if registered)
    tracking_numbers=["3SABCD0123456"],   # one per parcel, in parcel order
    label_pdfs=[pdf_bytes],      # optional, one per tracking number
    tracking_url=None,
)
```

- `create_shipment_from_delivery_note` uses ERPNext's `make_shipment` mapper. It is idempotent:
  while a non-cancelled Shipment links the Delivery Note, it returns that Shipment. Without
  `parcels` it uses one parcel with the Delivery Note's item weight (which must be in kg).
- `request_labels` never creates a second label. In a state that doesn't allow a request, it shows
  a message and changes nothing. The result shows up on the Shipment (label status, parcels) and as
  events.
- `register_external_label` needs a submitted Shipment whose label status is NOT_REQUESTED or
  FAILED, and exactly one tracking number per parcel. It runs in the caller's transaction.
  Registering the same numbers again does nothing.

## Returns API

`shipping_integrations.shipping.services.returns` ([ADR-017](../decisions.md#adr-017--return-shipments-and-postnl-return-v4-story-12-2026-11-15)). A return is a Shipment in the
other direction: picked up at the customer, delivered to the Carrier Account's return address. Its
label, tracking, events and printing work like an outbound Shipment's.

```python
from shipping_integrations.shipping.services import returns

name = returns.create_return(
    "SHIPMENT-00012",      # submitted, LABELLED, not a return itself; needs write permission on it
    parcels=None,          # default: one parcel with the original's first parcel weight
    reason="Wrong size",   # optional, kept as a comment on both Shipments
)

# No return product for the customer's country (create_return raises CapabilityError):
name = returns.register_customer_return(
    "SHIPMENT-00012",
    carrier_code="dhl",                 # the carrier the customer used
    tracking_numbers=["JJD000123456"],  # one per parcel
    reason="Broken",
)
```

- `create_return` submits the return Shipment and requests its label (`labels.request_labels`). It
  returns the return Shipment's name.
- Idempotent: while the original has an open return (submitted, label not voided), that return is
  returned instead of a second one, and its label is requested again if it isn't labelled yet. Void the
  return's label to allow a new return.
- `CapabilityError("No return product for <country> on this account. Ask the customer to ship it and
  register their tracking number")` when the account has no return product for the customer's country
  (PostNL: DE). Nothing is created; use `register_customer_return`.
- `register_customer_return` creates the return without a Carrier Account (no carrier label) and
  registers the customer's tracking number (`labels.register_external_label`).

Emailing the return label to the customer ([ADR-018](../decisions.md#adr-018--return-label-delivery-and-inbound-return-tracking-story-13-2026-11-15)):

```python
from shipping_integrations.shipping.services import return_delivery

address = return_delivery.send_return_label(
    "SHIPMENT-00013",      # the return Shipment, LABELLED
    to=None,               # default: the original's delivery contact email, its Contact, its Address
    resend=False,          # True to send it again after it was sent
)
```

- Sends at most once: once **Return Email Sent At** is set, it refuses unless `resend=True` (which adds a
  comment). It refuses an expired label, a return code the carrier doesn't allow sharing yet, a missing or
  invalid address, and a missing template (translated `frappe.ValidationError`, nothing sent).
- When the email can't be queued, it comments on the Shipment, logs `return_email` and raises
  `return_delivery.ReturnEmailError`. It checks no permissions: the caller does.

## Registering a carrier adapter

```python
# hooks.py of the app that ships the adapter
shipping_carriers = {"dhl": "my_app.carriers.dhl.adapter.DHLAdapter"}
```

- The class subclasses `shipping_integrations.shipping.core.adapter.BaseAdapter`, sets
  `code` (equal to the key) and `capabilities` (a `Capabilities`), and takes its HTTP client
  in `__init__(self, http)`. It implements `available_services` and only the methods its
  capabilities allow; the others raise `CapabilityError` from `BaseAdapter`.
- Adapters are pure: no frappe imports, no database. They receive an `AccountConfig`
  (credentials masked in its `repr`) and return the domain objects in
  `shipping/core/model.py`.
- A wrong `code`, missing `capabilities`, a class that isn't a `BaseAdapter`, or one code
  registered by two apps raises `ImportError` when the registry loads.
- Every adapter passes the contract suite:

  ```python
  from shipping_integrations.shipping.core.testing.contract import AdapterContractTests

  class TestDHLContract(AdapterContractTests, unittest.TestCase):
      def make_adapter(self): ...   # adapter with a fake HTTP client returning fixtures
      def make_account(self): ...   # AccountConfig with real-looking credentials
      def make_request(self): ...   # a valid ShipmentRequest (factories in core/testing)
      def tracking_numbers(self): ...  # when tracking_pull is on
  ```

  See `shipping/tests/core/test_contract.py` for a complete example.

## Development

In the Docker dev environment, run everything through `make` from the environment folder:

```bash
make test                                              # all tests on test.localhost
make test ARGS="--module shipping_integrations.shipping.tests.test_install"
make lint                                              # pre-commit: ruff, ruff-format, frappe semgrep, prettier, eslint
make migrate                                           # dev and test sites
```

On a plain bench, use `bench --site <test-site> run-tests --app shipping_integrations`.
The test site needs `allow_tests` on.

Pre-commit runs ruff (line length 110; rules `E,F,I,UP,B,SIM`), ruff-format and the
Frappe semgrep rules (pinned commit). Enable it in your clone:

```bash
cd apps/shipping_integrations
pre-commit install
```

## CI

- **CI** (`.github/workflows/ci.yml`): builds a Frappe/ERPNext version-15 bench, installs
  this app and runs the tests on every push to `main` and on pull requests.
- **Linters** (`.github/workflows/linter.yml`): pre-commit, the Frappe semgrep rules and
  pip-audit on pull requests.
