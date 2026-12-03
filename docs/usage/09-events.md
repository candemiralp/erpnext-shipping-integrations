# Events for other apps

Design: [ADR-016](../decisions.md#adr-016--event-outbox-and-consumer-hook-contract-story-11-2026-11-14).

Every label and tracking change writes a **Shipping Event**, in the same transaction. It is then handed to each
handler that installed apps register ([For developers](12-developers.md#subscribing-to-shipping-events)).
There is nothing to switch on: with no handlers registered, events are simply marked *Dispatched*. This app
registers one itself, for `return_label_created` (the [return email](08-returns.md#return-email)).

Shipping Manager, read-only: **Shipping Event** and **Shipping Event Delivery**.

| Event | When |
|---|---|
| `label_created`, `label_failed`, `label_voided` | Label workflow ([Shipments and labels](03-shipments.md), [Void and reprint](06-void-reprint.md)) |
| `handed_over`, `in_transit`, `out_for_delivery`, `available_for_pickup`, `delivered`, `exception`, `returned_to_sender` | A parcel's status changes ([Tracking](07-tracking.md)) |
| `return_label_created`, `return_in_transit`, `return_delivered` | The same for a return parcel ([Returns](08-returns.md)) |

## Deliveries

One **Shipping Event Delivery** per handler:

| Status | Meaning |
|---|---|
| Pending | Waiting to be delivered. A handler that asked to be called later stays Pending with a *Next Attempt At*. |
| Done | The handler finished. |
| Failed | The handler raised; *Last Error* says why. Retried after 1 min, 5 min, 30 min, 2 h, then every 6 h. |
| Dead | 8 failed attempts, or the handler's app was uninstalled. The notify role gets an immediate alert ([Monitoring](10-monitoring.md)). |

Failures are logged as `event_handler` in the Shipping Log, once per handler per 6 hours.

On a delivery:

- **Retry** (Failed or Dead): delivers again now, with a fresh set of attempts.
- **Mark done**: asks for a reason, kept as a comment. Use it when the consumer was handled another way.

A sweep every 5 minutes retries due deliveries and picks up events whose job was lost. Daily, Dispatched events
older than 90 days whose deliveries are all Done are deleted. Events with a Dead delivery are kept until handled.
