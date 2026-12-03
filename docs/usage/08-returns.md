# Returns

Design: [ADR-017](../decisions.md#adr-017--return-shipments-and-postnl-return-v4-story-12-2026-11-15), [ADR-018](../decisions.md#adr-018--return-label-delivery-and-inbound-return-tracking-story-13-2026-11-15).

A return is its own Shipment (**Is Return**, *Return Against* the original, *Return Mode*), picked up at the
customer and delivered to the Carrier Account's *Return Address*. Its label, parcels, tracking and printing
work like any Shipment's. Return labels are private files, like outbound labels. Shipping User and Manager.

## On request

1. On a labelled Shipment, **Return → Create return** asks the weight and a reason.
2. It creates, submits and labels the return, and opens it.
3. The customer gets the label by email ([Return email](#return-email)).

A second request while a return is open opens the same return. Other apps call `create_return`
([For developers](12-developers.md#returns-api)).

**No return product** for the customer's country (PostNL: DE): the dialog says so and offers **Register the
customer's return**. Enter the carrier and the tracking number the customer gives you.

## In the box

Set the Carrier Account's **Return Mode** to `In the box`. After every outbound label a follow-up job creates
the return label, so it can go into the parcel.

- A failure there never touches the outbound label: it is logged (`return_in_the_box`) and commented on the
  outbound Shipment, which then shows **Return → Retry return label**.
- No return is made for a country without a return product (a comment says so).
- **Print runs** put an in-the-box return label right after its outbound labels (**Include Return Labels**). A
  job makes the return label, so print a moment after the outbound label is ready. If the outbound label was
  printed first, print the return from its own Shipment (**Print labels**). On-request returns are not added:
  they go to the customer.
- Keep in-the-box off in production until PostNL confirms how these labels are billed (see below).

## PostNL return products

PostNL returns go through PostNL's **Return v4** API, from customers in **NL and BE**, to a return address in NL
or BE. Return v4 has no international returns yet, so there is **no return from DE**: the customer ships it and
you register their tracking number.

Add one product row per customer country: *Direction* `RETURN`, the **customer's** country, service level
`STANDARD`, and one of these tokens:

| Token | Means |
|---|---|
| `return_label` | a label the customer prints at home (PostNL "Single label", `consumerPrint`) |
| `return_code` | a code the customer shows at a PostNL point, where the label is printed (`retailPrint`) |

- With `return_code`, the parcel keeps the code (the barcode) and PostNL's code label (a 100 × 50 mm PDF,
  *Return Code Label*). Per PostNL, share only the code with the customer, and no earlier than 10 minutes after
  creation. The parcel also gets the full A6 label.
- One parcel per return, up to 31.5 kg. The customer needs an **email and a mobile number** (contact or
  address).
- The return is pre-announced when the label is made, and PostNL's return period (35 days) starts then:
  *Return Expires On* on the parcel.
- Whether PostNL charges a return label when it's created or only when scanned is still to be confirmed with
  PostNL (ADR-017).

## Return email

The customer gets the return label by email from ERPNext.

- **On request** returns are emailed automatically once their label exists. With a return code (PostNL
  `return_code`), only the code and its PDF are sent, never the full label, and not before the carrier allows
  it (PostNL: 10 minutes after the label; the email waits until then).
- **In the box** returns are not emailed: the label is in the parcel. **Return → Send return label** on the
  return Shipment sends it when the customer lost it.
- It goes to the email of the original Shipment's delivery contact (else its Contact, else its Address). The
  send dialog lets you give another address.
- Sent once: *Return Email Sent At* and *Return Email Sent To* on the return Shipment, and the email in its
  timeline. **Return → Resend return label** sends it again after a confirmation, and a comment records who
  resent it.
- **Retry email** appears when an on-request return wasn't emailed, e.g. without an address or when the email
  couldn't be queued (commented, logged as `return_email`). When something blocks sending (no template, an
  expired label, a code the carrier doesn't allow sharing yet), the form says why instead. An expired label
  can't be sent: void the return and create a new return label.

**Template.** *Shipping Settings → Return Email Template*. The app creates **Shipping Return Label** on install
and never changes it afterwards; edit it to your wording. It is rendered with `customer_name`, `shipment` (the
return), `original_shipment`, `return_code`, `expires_on` and `carrier` only: no prices, no order contents.
Write the drop-off instructions in the template.

**Sender.** *Return Email Sender* picks the Email Account; empty uses the default outgoing account. The label
PDFs go as attachments of their private files, never as links.

## Where the shipping app stops

When the return parcel arrives, it records `DELIVERED` and emits `return_delivered`. Sales Returns, restocking,
credit notes and marketplace refunds are done in ERPNext or by apps that subscribe to `return_delivered`
([Events](09-events.md)).
