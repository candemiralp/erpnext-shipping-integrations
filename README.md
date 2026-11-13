### Shipping Integrations

A carrier-neutral shipping app for ERPNext (v15). It creates labels, prints them, tracks
parcels and handles return shipments, starting with PostNL for NL / BE / DE. It emits
events that other apps can subscribe to.

### Boundary

This app depends **only on ERPNext** (`required_apps = ["erpnext"]`). It never imports
from or mentions marketplace or e-commerce apps. Other apps integrate with it only
through the extension hooks below. Carrier-specific code stays in
`shipping/carriers/<code>/`.

It cannot be installed next to `erpnext_shipping`. Both apps write the same Shipment
fields, so installing or migrating fails with a clear message if it is present (see
`docs/decisions.md`, ADR-003).

### Extension hooks

Other apps declare these in their `hooks.py`. This app resolves code to run only from
these hooks, never from strings stored in the database.

| Hook | Purpose | Defined in |
|---|---|---|
| `shipping_carriers` | register carrier adapters | story 02 |
| `shipping_event_handlers` | subscribe to shipping events (outbox) | story 11 |

This app registers one carrier itself, `external` (labels made elsewhere; see below).
`shipping_event_handlers` is empty for now; its shape is documented in story 11.

#### Label API (for other apps)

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
  a message and changes nothing. The result shows up on the Shipment (label status, parcels) and,
  from story 11, as events.
- `register_external_label` needs a submitted Shipment whose label status is NOT_REQUESTED or
  FAILED, and exactly one tracking number per parcel. It runs in the caller's transaction.
  Registering the same numbers again does nothing.

#### Registering a carrier adapter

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

### Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch develop
bench --site <site> install-app shipping_integrations
```

ERPNext must already be on the bench.

### How to use / operate

- **Roles.**
  - **Shipping User**: create Shipments, request and print labels, create returns.
  - **Shipping Manager**: everything, including carrier accounts, settings, logs and the outbox.

  Both are created on install and re-created on every `bench migrate` if missing.
  Shipping Users have no access to carrier accounts, settings or logs.
- **Custom fields** on ERPNext DocTypes use the `si_` prefix. They are defined in
  `shipping_integrations/setup/custom_fields.py` and applied on install and every migrate.
  Don't edit them in the Customize Form; the next migrate overwrites them.
- **Decisions and carrier specs.** `docs/decisions.md` (ADR log) and `docs/carriers/`.
- **Carrier Account** (Shipping Manager only). Create one per carrier contract, company
  and environment:
  - Pick the **Carrier** (only carriers registered by installed apps are offered) and the
    **Environment** (Sandbox by default). New accounts are **disabled** until you enable them.
  - Fill the credentials the carrier requires; the form marks them as required, and saving
    fails with the full list of what's missing. Secrets are stored encrypted (Password fields).
  - **Sender Address** must be an address of the company; **Return Address** defaults to it.
  - **Products** map (direction, country, service level) to the carrier's product code.
  - Only one enabled Production account per carrier and company, unless **Allow Multiple
    Production Accounts** is set.
  - **Rate Limit per Minute** (default 60) caps the calls this account makes, shared by all
    workers. Over the limit a call fails with a rate-limit error and the job retries later.
    If Redis is down, carrier calls fail instead of bypassing the limit.
  - **Test connection** (saved account) authenticates afresh and makes one cheap read.
    Saving never calls the carrier.
- **Shipping Settings** (Shipping Manager): master switch **Enabled** (off by default; the
  scheduled jobs do nothing while it is off), default account and service level,
  **Debug Logging**, retention days for labels and logs, tracking window, and the role that
  is notified about failures.
- **Shipping Log** (Shipping Manager, read-only). Every failed carrier call, every
  successful non-GET call, and with **Debug Logging** also every successful GET. Request and
  response are redacted (credentials, tokens and keys become `***`), label bytes are
  replaced with `<binary N bytes>`, and bodies are cut at 64 KB. Rows older than **Log
  Retention (Days)** (default 90) are deleted daily.

- **Shipment** (Shipping User and Manager). A collapsible **Shipping Integrations** section adds
  the Carrier Account, Service Level and Options (a JSON list, e.g. `["SIGNATURE"]`), plus read-only
  label status, parcel status and the carrier reference. On a new Shipment (also from Delivery Note →
  Create → Shipment) the account and service level default from Shipping Settings while **Enabled** is on.
  - Saving a draft with a Carrier Account checks everything a label needs and shows every problem in
    one orange message. The draft is saved anyway.
  - **Submit** runs the same check and refuses while any problem is left. It sets the carrier reference
    to the Shipment name. The check never calls the carrier.
  - Each parcel row counts `count` boxes. Weight (kg) is required.
  - Only NL, BE and DE addresses are accepted for now.
  - Shipping Users can submit but not cancel; Shipping Managers can cancel. To use a Shipment, users
    also need read access to Delivery Note, Address, Contact and Customer (e.g. Stock User).
- **Addresses.** Street, house number and addition come from Address Line 1, e.g. `Kerkstraat 12-3`,
  `Rue Royale 12 bus 3`, `Platz der 17. Juni 2`. Text that can't be split with certainty is refused,
  never guessed. Use the **Check for shipping** button on the Address (Shipping roles; it needs write
  access to the address): it shows the split, lets you correct it, and saves it on the address. A
  saved split wins over Address Line 1. Changing Address Line 1 afterwards clears it.
- **Labels** (Shipping User and Manager, master switch **Enabled** on).
  - On a submitted Shipment, **Create label** queues the label job. In the list view, select
    Shipments and use **Actions → Create labels**; the message lists the ones that were skipped and
    why.
  - Every parcel of a Shipment goes in **one** carrier call. A carrier that takes one parcel per
    shipment refuses multi-parcel Shipments at submit; nothing is split silently.
  - Label status:
    - **NOT_REQUESTED**: no label yet. Create label is offered.
    - **REQUESTED**: the job is running.
    - **LABELLED**: one Shipping Parcel per box, with its tracking number and a private label PDF.
      The Shipment shows the carrier, service, first tracking number and tracking URL, and its
      status is Booked.
    - **FAILED**: the reason is in **Label Problem** and in the comments.
      - A data problem: fix the Shipment or address, then Create label again.
      - Rejected credentials: a Shipping Manager fixes the Carrier Account (the notify role is
        alerted).
      - A **temporary** problem: retried automatically, after attempt × 10 minutes, up to 5 attempts.
    - **UNKNOWN**: the carrier may or may not have made the label (timeout, gateway error, the job
      stopped). Nothing is sent again blindly. The app checks with the carrier: by our reference
      where the carrier supports that, or by re-sending the same reserved tracking numbers. **Resolve**
      runs the check now; otherwise it runs 10 minutes later, then hourly. When the carrier can't
      be asked, the Shipment says so ("check the carrier portal for reference …"), the notify role
      is alerted, and a **Shipping Manager** chooses **Label → Mark as not created** (then Create
      label again) or **Label → Enter tracking manually**.
  - A scheduled sweep runs every 10 minutes (only while Enabled is on). It retries temporary
    failures, turns Shipments stuck in REQUESTED for more than 10 minutes into UNKNOWN, and
    resolves UNKNOWN ones.
- **External carrier.** For labels made elsewhere (e.g. by a marketplace). A Carrier Account with
  carrier **External** can be selected on a Shipment, but it never creates labels: Create label
  fails with a clear message. Register the tracking numbers through `register_external_label`. The
  parcels keep the real carrier's code, so tracking (story 09) can use that carrier when it is
  installed; otherwise they aren't tracked.
- **Shipping Parcel** (read-only). One record per physical box, created by the label workflow:
  tracking number, label, status. Nobody creates or edits parcels by hand.

### Development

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

### CI

- **CI** (`.github/workflows/ci.yml`): builds a Frappe/ERPNext version-15 bench, installs
  this app and runs the tests on every push to `develop` and on pull requests.
- **Linters** (`.github/workflows/linter.yml`): pre-commit, the Frappe semgrep rules and
  pip-audit on pull requests.

### License

mit
