# Shipments and labels

Design: [ADR-007](../decisions.md#adr-007--label-workflow-and-the-external-carrier-story-05-2026-11-13), [ADR-012](../decisions.md#adr-012--label-ux-ship-with-carrier-labels-on-the-shipment-shipping-desk-story-06a-2026-11-14), [ADR-009](../decisions.md#adr-009--deleting-shipping-parcels-2026-11-14).

The normal flow takes one page: Delivery Note → **Ship with carrier** → the Shipment shows its label →
**Print labels**. Shipping Settings must be **Enabled**. Users need read access to Delivery Note, Address,
Contact and Customer (e.g. Stock User) next to their Shipping role.

## Ship with carrier

1. On a submitted Delivery Note click **Ship with carrier**.
2. Choose the *Carrier Account* and *Service Level* (defaults from Shipping Settings), the number of *Boxes*
   and the *Weight per Box (kg)*, pre-filled from the items' net weight in kg.
3. **Ship** creates and submits the Shipment, requests the label and opens the Shipment.

- When something is missing (e.g. an address that can't be split), the Shipment stays a **draft** and lists
  every problem. Nothing is sent to the carrier. Fix the cause and submit the draft.
- Clicking again never creates a second Shipment. With a Shipment, the Delivery Note shows its shipping
  status and **View Shipment**.
- **No shipment needed** (Delivery Note → *Shipping*) marks a note that leaves without a carrier label
  (pickup, own delivery). **Shipment needed after all** undoes it.

## The Shipment

A collapsible **Shipping Integrations** section adds the *Carrier Account*, *Service Level* and *Options* (a
JSON list, e.g. `["SIGNATURE"]`), plus the read-only label status, parcel status and carrier reference. On a
new Shipment (also from Delivery Note → *Create → Shipment*) the account and service level default from
Shipping Settings while **Enabled** is on.

- Saving a draft with a Carrier Account checks everything a label needs and shows every problem in one
  orange message. The draft is saved anyway.
- **Submit** runs the same check and refuses while any problem is left. It sets the carrier reference to the
  Shipment name. The check never calls the carrier.
- Each parcel row counts `count` boxes. *Weight (kg)* is required.
- Shipping Users can submit but not cancel; Shipping Managers can cancel.

## Creating the label

**Create label** on a submitted Shipment queues the label job (**Ship with carrier** does this for you). In
the Shipment list, select Shipments and use **Actions → Create labels**: the message lists the ones that were
skipped and why.

Every parcel of a Shipment goes in **one** carrier call. A carrier that takes one parcel per shipment refuses
multi-parcel Shipments at submit; nothing is split silently.

While the label is created the form says *Creating label…* and updates by itself. A failure shows its reason
at the top.

| Label status | Meaning |
|---|---|
| `NOT_REQUESTED` | No label yet. **Create label** is offered. |
| `REQUESTED` | The label job is running. |
| `LABELLED` | One Shipping Parcel per box, with its tracking number and a private label PDF. The Shipment shows the carrier, service, first tracking number and tracking URL, and its status is *Booked*. |
| `FAILED` | The reason is in *Label Problem* and in the comments. A data problem: fix the Shipment or address, then **Create label** again. Rejected credentials: a Shipping Manager fixes the Carrier Account (the notify role gets an immediate alert). A **temporary** problem is retried automatically after attempt × 10 minutes, up to 5 attempts. |
| `UNKNOWN` | The carrier may or may not have made the label (timeout, gateway error, the job stopped). See below. |
| `VOIDED` | The labels were voided ([Void and reprint](06-void-reprint.md)). |

**UNKNOWN.** Entering it sends the notify role an immediate alert. Nothing is sent again blindly: the app
checks with the carrier, by our reference where the carrier supports that, or by re-sending the same reserved
tracking numbers. **Resolve** runs the check now; otherwise it runs 10 minutes later, then hourly. When the
carrier can't be asked, the Shipment says so ("check the carrier portal for reference …"), the notify role is
alerted, and a **Shipping Manager** chooses **Label → Mark as not created** (then **Create label** again) or
**Label → Enter tracking manually**.

A sweep every 10 minutes (only while **Enabled** is on) retries temporary failures, turns Shipments stuck in
`REQUESTED` for more than 10 minutes into `UNKNOWN`, and resolves `UNKNOWN` ones.

## Labels on the Shipment

The **Labels** section lists each parcel: tracking link, status, printed (when and by whom) or not,
**Open label**, and **Reprint** for a printed label. **Print labels** prints the unprinted labels as one PDF;
afterwards confirm with **Mark as printed** ([Printing](05-printing.md)). *Connections* list the parcels.

## Shipping Parcel

Read-only: one record per physical box, created by the label workflow (tracking number, label, status).
Nobody creates or edits parcels by hand.

- **Open label** shows the label PDF. That only views it; printing is recorded through print runs.
  **Reprint label** opens the stored label again and counts it as a print ([Void and reprint](06-void-reprint.md)).
- A **Shipping Manager** can delete a parcel that has no tracking number or label, or any parcel of a
  **cancelled** Shipment (its label file is deleted with it). To clean up a labelled Shipment: cancel it,
  delete its parcels, then delete the Shipment. Deleting doesn't cancel anything at the carrier.

## Shipping desk: Delivery Notes to Ship

The report **Delivery Notes to Ship** (Shipping roles) shows every submitted Delivery Note with its shipping
status:

| Shipping Status | Meaning |
|---|---|
| Not shipped | No Shipment yet. |
| Shipment draft | A draft Shipment, usually with problems to fix. |
| Awaiting label | Label not requested yet, or the label job is running. |
| Label unknown | Needs **Resolve**. |
| Label failed | See the Shipment. |
| Labelled, not printed | Ready for the printer. |
| Printed | Done. |
| Label voided | Use **Duplicate for new label** on the Shipment. |
| Not required | Marked **No shipment needed**. |

The default filter **To do** hides *Printed* and *Not required*.

- Row buttons: **Ship**, **Print** and **Open**.
- Tick rows, then use **Ship selected** (each with its item weight; problems are listed per note),
  **Print selected** (one PDF for all), or **No shipment needed**. Every refresh, including the one after an
  action, clears the ticks: tick the rows again for the next action.
