# Tracking

Design: [ADR-014](../decisions.md#adr-014--tracking-polling-engine-and-postnl-status-story-09-2026-11-14), [ADR-015](../decisions.md#adr-015--tracking-webhooks-postnl-tracking-webhook-v1-not-available-story-10-paused-story-10-2026-11-14).

Parcel status is kept up to date by polling the carrier. Webhooks aren't used yet: PostNL hasn't published its
Tracking Webhook (ADR-015).

1. Tick **Tracking Enabled** in Shipping Settings (off by default). Each Carrier Account has its own
   **Tracking Enabled** (on by default) to leave one account out.
2. Every 15 minutes the poller asks the carrier about the parcels that are due, per Carrier Account, in
   batches of *Tracking Batch Size*. The first poll is scheduled when the label is created.

   | Parcel status | Next poll |
   |---|---|
   | `CREATED`, `PRE_ANNOUNCED` | +4h, only between 08:00 and 22:00 |
   | `HANDED_OVER`, `IN_TRANSIT`, `EXCEPTION` | +2h |
   | `OUT_FOR_DELIVERY`, `AVAILABLE_FOR_PICKUP` | +1h |
   | `DELIVERED`, `RETURNED_TO_SENDER`, `CANCELLED`, voided, or older than *Tracking Max (Days)* | stops |
   | A return label still unused (`CREATED`, `PRE_ANNOUNCED`) after its *Return Expires On* | stops |

3. A failed poll is retried after 30 minutes × the number of failures, at most 4 hours (the parcel's *Poll
   Attempts*). When the carrier rejects the credentials, that account stops for the run, the failure is logged
   once per 6 hours, and the notify role gets an immediate alert ([Monitoring](10-monitoring.md)).

## What you see

- The parcel's *Status*, *Status Detail*, *Last Event At* and *Delivered At*, and the Shipment's *Parcel
  Status*: its least advanced parcel, but any `EXCEPTION` wins.
- A **Tracking** timeline on the parcel and on the Shipment (**Shipping Tracking Event**: read-only, one row
  per carrier event, never stored twice).
- **Stalled** on a parcel: in transit without a new event for 72 hours. Polling goes on. An unused return label
  (no events after its creation is normal, e.g. in the box) is never stalled.

How PostNL's codes map to these statuses: [PostNL and other carriers](04-carriers.md#tracking).

## Refresh tracking

The **Refresh tracking** button (on the parcel and on a labelled Shipment; Shipping User and Manager) asks the
carrier now. It runs at most once per 5 minutes per parcel; within that time the button says so.

## Odd events

- Events dated more than 24 hours in the future are stored but don't change the status (clock skew, logged as
  `tracking_clock_skew`).
- Malformed events are logged (`tracking_ingest`) and skipped.

Each status change emits a shipping event for other apps ([Events](09-events.md)).
