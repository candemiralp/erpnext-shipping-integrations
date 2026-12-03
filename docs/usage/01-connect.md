# Connect a carrier

Design: [ADR-005](../decisions.md#adr-005--carrier-account-http-client-auth-and-shipping-log-story-03-2026-11-13), [ADR-010](../decisions.md#adr-010--deleting-shipping-log-rows-2026-11-14).

## Roles

- **Shipping User**: create Shipments, request and print labels, create returns.
- **Shipping Manager**: everything, including carrier accounts, settings, logs and the outbox.

Both are created on install and re-created on every `bench migrate` if missing. Shipping Users have no access
to carrier accounts, settings or logs.

Custom fields on ERPNext DocTypes use the `si_` prefix. They are defined in
`shipping_integrations/setup/custom_fields.py` and applied on install and every migrate. Don't edit them in
*Customize Form*: the next migrate overwrites them.

## Carrier Account

Shipping Manager only. Create one per carrier contract, company and environment.

1. Pick the **Carrier** (only carriers registered by installed apps are offered) and the **Environment**
   (*Sandbox* by default). In this dev environment use **sandbox** credentials only.
2. Fill in the credentials the carrier requires. The form marks them as required, and saving fails with the
   full list of what's missing. Secrets are stored encrypted (Password fields). For PostNL see
   [PostNL and other carriers](04-carriers.md).
3. **Sender Address** must be an address of the company. **Return Address** defaults to it and must be the
   company's too: returns are delivered there.
4. **Return Mode**: `None` (default), `On request` or `In the box` (see [Returns](08-returns.md)).
5. **Products** map (direction, country, service level) to the carrier's product code.
6. Save, then click **Test connection**. It authenticates afresh and makes one cheap read. Saving never calls
   the carrier.
7. New accounts are **disabled**: tick **Enabled** to use one.

- Only one enabled Production account per carrier and company, unless **Allow Multiple Production Accounts**
  is set.
- **Rate Limit per Minute** (default 60) caps the calls this account makes, shared by all workers. A job over
  the limit waits for the next window. If Redis is down, carrier calls fail instead of bypassing the limit.

## Shipping Settings

Shipping Manager.

| Field | What it does |
|---|---|
| **Enabled** | Master switch, off by default. The scheduled jobs do nothing while it's off. |
| *Default Account*, *Default Service Level* | Defaults for new Shipments and for **Ship with carrier**. |
| **Debug Logging** | Also log successful read (GET) calls to the Shipping Log. |
| *Label Retention (Days)*, *Log Retention (Days)* | See [Monitoring](10-monitoring.md#retention). |
| *Notify Role* | Receives alerts and the daily digest (see [Monitoring](10-monitoring.md)). |
| **Tracking Enabled**, *Tracking Batch Size*, *Tracking Max (Days)* | See [Tracking](07-tracking.md). |
| *Return Email Template*, *Return Email Sender* | See [Returns](08-returns.md#return-email). |

## Shipping Log

Shipping Manager, read-only. Every failed carrier call, every successful non-GET call, and with **Debug
Logging** also every successful GET.

- Request and response are redacted: credentials, tokens and keys become `***`, label bytes are replaced with
  `<binary N bytes>`, and bodies are cut at 64 KB.
- Rows older than *Log Retention (Days)* (default 90) are deleted daily.
- A Shipping Manager can also delete rows by hand (e.g. sandbox test noise). A deleted row is gone for good,
  so keep failures you still need.
