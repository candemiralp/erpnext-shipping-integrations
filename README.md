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

This app registers two carriers itself: `external` (labels made elsewhere) and `postnl` (see below).
It registers no event handlers.

#### Subscribing to shipping events (public API)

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

#### Returns API (for other apps)

`shipping_integrations.shipping.services.returns` (story 12, ADR-017). A return is a Shipment in the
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

Emailing the return label to the customer (story 13, ADR-018):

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
  - **Sender Address** must be an address of the company; **Return Address** defaults to it and must
    be the company's too (returns are delivered there).
  - **Return Mode**: `None` (default), `On request`, or `In the box` (see *Returns*).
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
  is notified about failures. **Tracking Enabled** (off by default) and **Tracking Batch Size**
  control parcel tracking (see *Tracking*). **Return Email Template** and **Return Email Sender**
  control the return email (see *Returns*).
- **Shipping Log** (Shipping Manager, read-only). Every failed carrier call, every
  successful non-GET call, and with **Debug Logging** also every successful GET. Request and
  response are redacted (credentials, tokens and keys become `***`), label bytes are
  replaced with `<binary N bytes>`, and bodies are cut at 64 KB. Rows older than **Log
  Retention (Days)** (default 90) are deleted daily (see *Retention*). A Shipping Manager can also delete rows by
  hand (e.g. sandbox test noise); a deleted row is gone for good, so keep failures you still need.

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
      - Rejected credentials: a Shipping Manager fixes the Carrier Account (the notify role gets an
        immediate alert, see *Monitoring*).
      - A **temporary** problem: retried automatically, after attempt × 10 minutes, up to 5 attempts.
    - **UNKNOWN**: the carrier may or may not have made the label (timeout, gateway error, the job
      stopped). Entering UNKNOWN sends the notify role an immediate alert (see *Monitoring*). Nothing is sent again blindly. The app checks with the carrier: by our reference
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
- **PostNL carrier** (`postnl`, outbound NL → NL / BE / DE through PostNL's v4 APIs). It creates
  pre-announced labels: PDF, 10x15 portrait, one per parcel. Details and open checks are in
  `docs/decisions.md` (ADR-008), and the specs are in `docs/carriers/postnl/`.
  - **Carrier Account.** Carrier **PostNL**, then:
    - **Environment**: Sandbox uses `api-sandbox.postnl.nl`, Production uses `api.postnl.nl`.
    - **API Key**: from Mijn PostNL Zakelijk → API management. The key needs access to the v4 Shipment
      API; for the sandbox, request it through PostNL support. PostNL v4 uses this key only, not OAuth.
    - **Customer Code** (e.g. `DEVC`) and **Customer Number**: PostNL checks them together with the key.
    - **Sender Address**: an NL address of the company, with an email. PostNL requires the sender's
      company name and email.
  - **Products.** One row per (OUTBOUND, country, service level) your PostNL contract covers. **Carrier
    Product** is one of the tokens below, or several joined with `+` (e.g. `signature+stated_address_only`).
    A service without a row isn't offered for that country. An unknown token, or one for another country,
    blocks submit.

    | Token | Means | Countries |
    |---|---|---|
    | `standard` | parcel, no extra services | NL, BE |
    | `signature` | signature on delivery | NL, BE |
    | `stated_address_only` | no delivery to neighbours (NO_NEIGHBOUR) | NL, BE |
    | `age_check_18` | ID check 18+ | NL |
    | `insured` | increased liability, up to EUR 5,000 (Shipment's value of goods) | NL, BE |
    | `eu_track_trace` | Parcel EU Track & Trace | DE |
    | `eu_insured` | Parcel EU Insured (up to EUR 50) | DE |
    | `eu_insured_plus` | Parcel EU Insured Plus (up to EUR 500) | DE |

    Typical rows: NL and BE `STANDARD → standard`, `SIGNATURE → signature`, `NO_NEIGHBOUR →
    stated_address_only`; NL `AGE_CHECK_18 → age_check_18`; `INSURED → insured`; DE `STANDARD →
    eu_track_trace` and `INSURED → eu_insured_plus`. Options on a Shipment need their own rows.
  - **Checks before the call.**
    - Parcels: up to 31.5 kg each. Up to 50 per Shipment to NL/BE (one multicollo shipment), exactly
      one to DE.
    - The receiver needs an email for BE and DE.
    - PostNL's field lengths apply: 35 characters for name, company and city.
  - **Test connection** reserves one PostNL barcode. PostNL has no cheaper check, and the barcode
    costs nothing.
  - **Labels.**
    - Barcodes are reserved and stored first, then one call creates the labels and pre-announces the
      parcels.
    - After a timeout the Shipment is UNKNOWN, and Resolve sends the same barcodes again. PostNL accepts
      a pre-announcement for a barcode until it is scanned, so no second set of parcels is created.
      This is still to be confirmed in the sandbox (ADR-008).
    - PostNL can't cancel a label. **Void labels** voids it in ERPNext only: destroy the printed label.
      Whether unused labels are free is still to be confirmed with PostNL (ADR-013).
    - Each parcel gets a tracking URL on `jouw.postnl.nl`. Parcels to DE also get PostNL's **partner
      tracking number** (the last-mile carrier's), shown on the parcel.
  - **Returns** go through PostNL's **Return v4** API (ADR-017), from customers in **NL and BE**, to a
    return address in NL or BE. Return v4 has no international returns yet, so there is **no return
    from DE**: the customer ships it and you register their tracking number.
    - Add one row per customer country: **Direction** `RETURN`, the **customer's** country, service
      level `STANDARD`, and one of these tokens:

      | Token | Means |
      |---|---|
      | `return_label` | a label the customer prints at home (PostNL "Single label", `consumerPrint`) |
      | `return_code` | a code the customer shows at a PostNL point, where the label is printed (`retailPrint`) |

      With `return_code`, the parcel keeps the code (the barcode) and PostNL's code label (a 100 × 50 mm
      PDF, **Return Code Label**). Per PostNL, share only the code with the customer, and no earlier than
      10 minutes after creation (story 13). The parcel also gets the full A6 label.
    - One parcel per return, up to 31.5 kg. The customer needs an **email and a mobile number** (contact
      or address).
    - The return is pre-announced when the label is made, and PostNL's return period (35 days) starts
      then: **Return Expires On** on the parcel. Whether PostNL charges a return label when it's created or
      only when scanned is still to be confirmed with PostNL (ADR-017).
  - **Tracking** uses PostNL's Shippingstatus **v2**, because there is no v4 status API yet (ADR-014).
    The same API key needs access to it. It makes one call per parcel and reads the full history. A
    parcel returned to the sender shows RETURNED_TO_SENDER, not DELIVERED. A **return** parcel that
    arrives with us ("return shipment delivered", `J63`) is DELIVERED (ADR-018). An unknown PostNL code is
    shown as IN_TRANSIT (sorting phase) or EXCEPTION, and logged once in the Shipping Log
    (`postnl_status`), so the map can be completed.
  - **Printing.** Print the PDF on the 10x15 printer at **100% scale** (no "fit to page"); PostNL
    forbids scaling labels. Check a test print scans before going live.
- **Shipping Parcel** (read-only). One record per physical box, created by the label workflow:
  tracking number, label, status. Nobody creates or edits parcels by hand. A **Shipping Manager**
  can delete a parcel that has no tracking number or label, or any parcel of a **cancelled**
  Shipment (its label file is deleted with it). To clean up a labelled Shipment, cancel it, delete
  its parcels, then delete the Shipment. Deleting doesn't cancel anything at the carrier.
  **Open label** on the parcel shows its label PDF. That only views the label; printing is recorded
  through print runs. **Reprint label** opens the stored label again and counts it as a print (see
  *Void and reprint*).
- **Shipping from the Delivery Note** (story 06a). The normal flow is Delivery Note → **Ship with
  carrier** → the Shipment shows its label → **Print labels**.
  - **Ship with carrier** (submitted Delivery Note). Choose the Carrier Account and service (defaults
    from Shipping Settings), the number of boxes and the weight per box (pre-filled from the items'
    weight in kg). It creates and submits the Shipment, requests the label, and opens the Shipment.
    - When something is missing (e.g. an address that can't be split), the Shipment stays a draft and
      lists every problem. Nothing is sent to the carrier.
    - Clicking again never creates a second Shipment.
  - On the **Shipment**:
    - While the label is created, it says *Creating label…* and updates by itself.
    - When the label failed, the reason is shown at the top.
    - The **Labels** section lists each parcel: tracking link, status, printed or not, **Open label**,
      and **Reprint** for a printed label.
    - **Print labels** prints the unprinted labels as one PDF (a print run). Afterwards, confirm with
      **Mark as printed**.
    - **Connections** list the parcels.
  - **No shipment needed** (Delivery Note → Shipping) marks a note that leaves without a carrier label
    (pickup, own delivery). **Shipment needed after all** undoes it.
  - **Delivery Notes to Ship** (report, Shipping roles) is the shipping desk. It shows every submitted
    Delivery Note with its shipping status. The default filter **To do** hides printed and not-required
    notes.
    - Row buttons: **Ship**, **Print** and **Open**.
    - Tick rows, then use **Ship selected** (each with its item weight; problems are listed per note),
      **Print selected** (one PDF for all), or **No shipment needed**.
  - Users need read access to Delivery Notes (e.g. Stock User) next to their Shipping role.
- **Print runs** (Shipping User and Manager). Many labels merged into one PDF, so a whole batch prints
  in one dialog on the thermal printer, and each parcel records when it was printed and by whom.
  - **Start a run**: in the Shipment list, select Shipments and use **Actions → Create print run**
    (their unprinted labels). Or create a run and use **Add all unprinted labels** (every unprinted,
    non-voided label of the company).
  - **Build PDF** checks every label and merges them in the run's order, pages unchanged. Runs of more
    than 20 labels are built in the background. With **Include Return Labels**, an in-the-box return
    label follows its outbound label (from story 12).
  - **Open / Print** opens the merged PDF. After printing, **Mark as printed** records the time and the
    user on the run and on every parcel. A printed run is final.
  - **Reprints**: a label that was printed before is only accepted in a run with **Reprint** ticked.
    Such parcels are marked as reprints in the run, and Mark as printed comments on each of them.
  - **Failed**: a label that is missing, unreadable or the wrong size fails the run. The comment names
    each parcel and the reason. Fix it, or remove the parcel (only a Draft run can change), and build
    again.
  - A parcel can be in only one open (Draft or Ready) run. Delete a run you don't need to free its
    parcels. Printed runs can be deleted only by a Shipping Manager.
  - Shipping Users see every run but change and delete only their own.
- **Void and reprint** (story 08).
  - **Void labels** (Shipment → Label, Shipping role and write permission): for labels that won't be
    used. Give a reason.
    - Only while the label status is LABELLED and no parcel has been scanned by the carrier (CREATED or
      PRE_ANNOUNCED). A parcel the carrier has already scanned can't be voided: create a return instead.
    - Carriers that can void get a void call per parcel. Carriers that can't (PostNL, External) are
      voided here only, and the comment says to destroy the printed labels.
    - When every parcel is voided, the Shipment shows *Labels voided*; its parcels leave open print
      runs (a Ready run goes back to Draft) and tracking stops. When the carrier refuses some parcels,
      the Shipment stays LABELLED, the comment lists them, and **Void labels** can be pressed again.
    - Every attempt is in the Shipping Log (operation `label_void`).
  - **Duplicate for new label** (on a voided Shipment): cancels the voided Shipment and opens a draft
    copy with the same Delivery Notes, addresses and parcels. Check the parcels, submit, and create the
    label. The new Shipment gets new tracking numbers; a voided number is never used again.
  - **Cancel** a Shipment only after its labels are voided ("Void the labels first").
  - **Reprint label** (parcel form, or Reprint in the Shipment's Labels section, read permission): opens
    the stored label PDF again. It never asks the carrier for a new label, so the barcode stays the
    same. The print count goes up and a comment records who and when. Voided labels can't be
    reprinted. When the stored file is missing, it says so and notifies the Shipping Managers; don't
    request a new label then, because that creates a new barcode.
  - Voided label files stay until the retention cleanup (see *Retention*), for the audit.
- **Returns** (story 12, Shipping User and Manager). A return is its own Shipment (**Is Return**,
  **Return Against** the original, **Return Mode**), picked up at the customer and delivered to the
  Carrier Account's **Return Address**. Its label, parcels, tracking and printing work like any Shipment's.
  - **On request**: on a labelled Shipment, **Return → Create return** asks the weight and a reason, then
    creates, submits and labels the return and opens it. Other apps call `create_return` (see *Returns
    API*). A second request while a return is open opens the same return.
  - **No return product** for the customer's country (PostNL: DE): the dialog says so and offers
    **Register the customer's return**: enter the carrier and the tracking number the customer gives you.
  - **In the box**: set the Carrier Account's **Return Mode** to `In the box`. After every outbound label a
    follow-up job creates the return label, so it can go into the parcel. A failure there never touches the
    outbound label: it is logged (`return_in_the_box`) and commented on the outbound Shipment, which then
    shows **Return → Retry return label**. No return is made for a country without a return product (a
    comment says so).
  - **Print runs** put an in-the-box return label right after its outbound labels (**Include Return
    Labels**). A job makes the return label, so print a moment after the outbound label is ready. If
    the outbound label was printed first, print the return from its own Shipment (**Print labels**).
    On-request returns are not added: they go to the customer (story 13).
  - Return labels are private files, like outbound labels.
  - **Return email** (story 13). The customer gets the return label by email from ERPNext:
    - **On request** returns are emailed automatically once their label exists (the app's own outbox
      handler on `return_label_created`). With a return code (PostNL `return_code`), only the code and its
      PDF are sent, never the full label, and not before the carrier allows it (PostNL: 10 minutes after
      the label; the delivery waits, Pending).
    - **In the box** returns are not emailed: the label is in the parcel. **Return → Send return label**
      on the return Shipment sends it when the customer lost it.
    - It goes to the email of the original Shipment's delivery contact (else its Contact, else its
      Address). The send dialog lets you give another address.
    - Sent once: **Return Email Sent At** and **Return Email Sent To** on the return Shipment, and the email
      in its timeline. **Return → Resend return label** sends it again after a confirmation, and a
      comment records who resent it.
    - **Retry email** appears when an on-request return wasn't emailed, e.g. without an address or when
      the email couldn't be queued (commented, logged as `return_email`). When something blocks sending
      (no template, an expired label, a code the carrier doesn't allow sharing yet), the form says why
      instead. An expired label can't be sent: void the return and create a new return label.
    - The template is **Shipping Settings → Return Email Template**. The app creates **Shipping Return
      Label** on install and never changes it afterwards; edit it to your wording. It is rendered with
      `customer_name`, `shipment` (the return), `original_shipment`, `return_code`, `expires_on` and
      `carrier` only: no prices, no order contents. Write the drop-off instructions in the template.
    - **Return Email Sender** picks the Email Account; empty uses the default outgoing account. The
      label PDFs go as attachments of their private files, never as links.
  - **Where the shipping app stops.** When the return parcel arrives, it records DELIVERED and emits
    `return_delivered`. Sales Returns, restocking, credit notes and marketplace refunds are done in
    ERPNext or by apps that subscribe to `return_delivered`.
- **Tracking** (story 09). Parcel status is kept up to date by polling the carrier. Webhooks follow in
  story 10.
  - **Switch it on**: Shipping Settings → **Tracking Enabled**. Each Carrier Account has its own
    **Tracking Enabled** (on by default) to leave one account out.
  - **Schedule.** Every 15 minutes the poller asks the carrier about the parcels that are due, per
    Carrier Account, in batches of **Tracking Batch Size**:

    | Parcel status | Next poll |
    |---|---|
    | CREATED, PRE_ANNOUNCED | +4h, only between 08:00 and 22:00 |
    | HANDED_OVER, IN_TRANSIT, EXCEPTION | +2h |
    | OUT_FOR_DELIVERY, AVAILABLE_FOR_PICKUP | +1h |
    | DELIVERED, RETURNED_TO_SENDER, CANCELLED, voided, or older than **Tracking Max (Days)** | stops |
    | A return label still unused (CREATED, PRE_ANNOUNCED) after its **Return Expires On** | stops |

    The first poll is scheduled when the label is created. A failed poll is retried after 30 minutes ×
    the number of failures, at most 4 hours (the parcel's **Poll Attempts**). When the carrier rejects
    the credentials, that account stops for the run, the failure is logged once per 6 hours, and the
    notify role gets an immediate alert (see *Monitoring*).
  - **What you see.**
    - The parcel's **Status**, **Status Detail**, **Last Event At** and **Delivered At**, and the
      Shipment's **Parcel Status** (its least advanced parcel; any EXCEPTION wins).
    - A tracking timeline on the parcel and on the Shipment (**Shipping Tracking Event**: read-only,
      one row per carrier event, never stored twice).
    - **Stalled** on a parcel: in transit without a new event for 72 hours. Polling goes on. An unused
      return label (no events after its creation is normal, e.g. in the box) is never stalled.
  - **Refresh tracking** (button on the parcel and on a labelled Shipment, Shipping User and Manager):
    asks the carrier now. It runs at most once per 5 minutes per parcel; within that time the button
    says so.
  - Events dated more than 24 hours in the future are stored but don't change the status (clock skew,
    logged as `tracking_clock_skew`). Malformed events are logged (`tracking_ingest`) and skipped.
  - Each status change emits a shipping event (`handed_over`, `in_transit`, `out_for_delivery`,
    `available_for_pickup`, `delivered`, `exception`, `returned_to_sender`) for the outbox (story 11).
    A return parcel emits `return_in_transit` (first movement) and `return_delivered` instead (story 13).
- **Event outbox** (Shipping Manager, read-only: **Shipping Event** and **Shipping Event Delivery**).
  - Every label and tracking change writes a Shipping Event in the same transaction. It is then handed
    to each handler that installed apps register (see *Subscribing to shipping events*). There is nothing
    to switch on: with no handlers registered, events are simply marked **Dispatched**. This app registers
    one itself, for `return_label_created` (the return email).
  - One **Shipping Event Delivery** per handler: Pending → Done, or Failed (with **Last Error**) and
    retried after 1 min, 5 min, 30 min, 2 h, then every 6 h. After 8 failed attempts it is **Dead**: the
    notify role gets an immediate alert (see *Monitoring*), and failures are logged as
    `event_handler` in the Shipping Log (once per handler per 6 hours). A handler that asked to be
    called later stays Pending with a **Next Attempt At**.
  - On a delivery: **Retry** (Failed or Dead: delivers again now, with a fresh set of attempts) and
    **Mark done** (asks for a reason, kept as a comment; use it when the consumer was handled another
    way).
  - A sweep every 5 minutes retries due deliveries and picks up events whose job was lost.
  - Housekeeping (daily, part of *Retention*): Dispatched events older than 90 days whose deliveries are
    all Done are deleted. Events with a Dead delivery are kept until handled.
- **Monitoring** (story 14). Problems reach the users of the **Notify Role** (Shipping Settings, default
  Shipping Manager) without anyone opening the logs.
  - **Workspace "Shipping"** in the sidebar (Shipping User and Manager). Number cards, each opening the
    filtered list:
    - Shipments with label **FAILED** or **UNKNOWN**;
    - labelled outbound parcels **not printed** for more than 24 hours (still CREATED / PRE_ANNOUNCED);
    - parcels **stalled** (no news for 72 h while moving) or in **EXCEPTION**;
    - event deliveries **Failed** or **Dead**;
    - Shipping Log **failures** in the last 24 hours.

    Users see only the cards of DocTypes they can read: a Shipping User sees the first three. Shortcuts:
    Delivery Notes to Ship, Shipments, Parcels, Print Runs, Carrier Accounts, Settings, Logs, Events,
    Event Deliveries.
  - **Daily digest** at 08:15 (system time zone), by email, only when there is something to report: the
    counts above, up to 20 links per list (and a link to all), and the Carrier Accounts whose credentials
    were rejected in the last 24 hours. It contains document names, statuses and operations only, never
    addresses, names or carrier messages.
  - **Immediate alerts** (a desk notification and an email) when a carrier rejects an account's
    credentials, an outbox delivery goes **Dead**, or a Shipment enters label status **UNKNOWN**. At most
    one per kind per hour; the cards and the next digest show the ones held back.
  - Emails need an outgoing **Email Account**. Without one the desk notification still arrives and the
    failure is logged (`alert_email`).
  - **Health** (Shipping Settings, read-only): per Carrier Account the last successful poll (also on the
    account as **Last Successful Poll**), the last webhook ("Not available" until the carrier has
    webhooks, story 10) and the last label created.
- **Retention** (story 14; daily, only while Enabled is on). Follow your privacy policy when setting the
  days.
  - Label and return-code **files** of parcels whose Shipment is final (DELIVERED, RETURNED_TO_SENDER,
    CANCELLED) for more than **Label Retention (Days)** (default 90, counted from delivery, else the last
    event, else the label). The parcel, its tracking number and its events stay; a reprint is no longer
    possible.
  - Files of **in-the-box return labels** that were never used (still CREATED / PRE_ANNOUNCED) and have
    expired.
  - Merged PDFs of print runs **Printed** more than Label Retention (Days) ago.
  - Shipping Log rows older than **Log Retention (Days)** and dispatched outbox events (see *Event
    outbox*).
  - Each run writes one Shipping Log row `retention` with the counts only. Address data on the Shipment
    is ERPNext's own record and isn't touched.
- **Smoke test** (story 14; Sandbox Carrier Accounts only, it refuses Production):

  ```bash
  bench --site <site> execute shipping_integrations.shipping.smoke.run --kwargs "{'account': 'PostNL Sandbox'}"
  ```

  It checks authentication, outbound labels to NL, BE and DE, a 2-parcel label, a return label from every
  country the account has a RETURN product for, a tracking fetch, and (when the carrier has webhooks) the
  webhook signature. Each step prints PASS, FAIL or SKIP. It calls the adapter directly, so it creates no
  Shipment or parcel (the calls are in the Shipping Log as usual), and it saves the PDFs to a temporary
  folder (printed at the end) for a test print.
- **Backups and restored copies.** A restored copy must never poll, label or receive webhooks for
  production. Right after restoring, before its scheduler runs:

  ```bash
  bench --site <copy> execute shipping_integrations.install.prepare_restored_copy
  ```

  It turns **Enabled** off, disables Production Carrier Accounts, replaces every webhook secret and drops
  cached carrier tokens. See `docs/go-live.md`.
- **Uninstalling** removes the DocTypes, the workspace, the number cards and the `si_` custom fields (they
  belong to the app's module), and the shipping roles' rules on Shipment. Shipments keep their core
  fields.
- **Thermal printer (VEVOR) operator notes.**
  - Driver paper size **100x150 mm (4x6")**, scale **100% / actual size** (never "fit to page"),
    browser margins **none**, headers and footers **off**.
  - PostNL labels are **A6 (105 × 148 mm)**: on 100 mm paper about 2.5 mm is cut off each side. Check a
    test print: the whole barcode and address must be on the label. Test-scan the first label of each
    new label format with a phone.
  - Labels must be A6 portrait within 3 mm; any other size fails the print run, so it's never scaled.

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
