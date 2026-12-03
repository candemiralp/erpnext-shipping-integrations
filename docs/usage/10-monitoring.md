# Monitoring and retention

Design: [ADR-019](../decisions.md#adr-019--monitoring-retention-smoke-test-and-hardening-story-14-2026-11-15).

You don't have to watch the logs: problems reach the users of the **Notify Role** (Shipping Settings, default
Shipping Manager) through the workspace, a daily e-mail and immediate alerts.

## Workspace "Shipping"

Open **Shipping** in the desk sidebar (Shipping User and Manager). Five counts; click one to open the matching
list:

| Card | Counts |
|---|---|
| Shipping Label Problems | Shipments with label status `FAILED` or `UNKNOWN` ([Shipments and labels](03-shipments.md)) |
| Shipping Unprinted Labels | Labelled outbound parcels not printed for more than 24 hours (still `CREATED` / `PRE_ANNOUNCED`) ([Printing](05-printing.md)) |
| Shipping Tracking Problems | Parcels **stalled** (no news for 72 h while moving) or in `EXCEPTION` ([Tracking](07-tracking.md)) |
| Shipping Delivery Problems | Event deliveries *Failed* or *Dead* ([Events](09-events.md)) |
| Shipping Log Failures | Shipping Log failures in the last 24 hours |

Users see only the cards of DocTypes they can read: a Shipping User sees the first three. Shortcuts: Delivery
Notes to Ship, Shipments, Parcels, Print Runs, Carrier Accounts, Settings, Logs, Events, Event Deliveries.

## Daily digest e-mail

At **08:15** (system time zone), by e-mail, **only when there is something to report**:

- the counts above, up to 20 links per list (and a link to all);
- the Carrier Accounts whose credentials were rejected in the last 24 hours.

It contains document names, statuses and operations only, never addresses, names or carrier messages.

## Immediate alerts

A desk notification and an e-mail when a carrier rejects an account's credentials, an outbox delivery goes
**Dead**, or a Shipment enters label status `UNKNOWN`. At most one per kind per hour; the cards and the next
digest show the ones held back.

E-mails need an outgoing **Email Account**. Without one the desk notification still arrives and the failure is
logged (`alert_email`).

## Health on Shipping Settings

The read-only *Health* section shows per Carrier Account the last successful poll (also on the account as
*Last Successful Poll*), the last webhook ("Not available" until the carrier has webhooks) and the last label
created. A poll time far in the past means tracking isn't running (check the scheduler: `bench doctor`, and
**Tracking Enabled**) or the carrier refuses the calls (check the Shipping Log).

## Retention

Daily, only while **Enabled** is on. Follow your privacy policy when setting the days. It deletes:

- label and return-code **files** of parcels whose Shipment is final (`DELIVERED`, `RETURNED_TO_SENDER`,
  `CANCELLED`) for more than *Label Retention (Days)* (default 90, counted from delivery, else the last event,
  else the label). The parcel, its tracking number and its events stay; a reprint is no longer possible;
- files of **in-the-box return labels** that were never used (still `CREATED` / `PRE_ANNOUNCED`) and have
  expired;
- merged PDFs of print runs *Printed* more than *Label Retention (Days)* ago;
- Shipping Log rows older than *Log Retention (Days)*, and dispatched outbox events ([Events](09-events.md)).

Each run writes one Shipping Log row `retention` with the counts only. Address data on the Shipment is
ERPNext's own record and isn't touched.
