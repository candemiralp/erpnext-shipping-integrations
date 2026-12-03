# Cutover and release checks

Design: [ADR-019](../decisions.md#adr-019--monitoring-retention-smoke-test-and-hardening-story-14-2026-11-15).

The switch for PostNL labels, NL / BE / DE, from the Shopify PostNL app to ERPNext. Tick each box when it's
done and write who did it and when.

## Before every release: sandbox smoke test

With a **Sandbox** Carrier Account (never production credentials here):

```bash
bench --site <site> execute shipping_integrations.shipping.smoke.run --kwargs "{'account': 'PostNL Sandbox'}"
```

It prints `PASS`, `FAIL` or `SKIP` for each step: authentication, outbound labels to NL, BE and DE, a 2-parcel
label, a return label from every country the account has a `RETURN` product for, a tracking fetch, and (when
the carrier has webhooks) the webhook signature. It refuses Production accounts. It calls the adapter directly,
so it creates no Shipment or parcel (the calls are in the Shipping Log as usual), and it saves the PDFs to a
temporary folder (printed at the end) for a test print.

## 1. Sandbox

- [ ] The Sandbox Carrier Account (e.g. "PostNL Sandbox") has the contract's products, outbound and return.
- [ ] The smoke test is green: every step `PASS`. "webhook signature" is `SKIP` until PostNL publishes its
      webhook (ADR-015).
- [ ] Test prints from the smoke test's folder on the **VEVOR** printer ([Printing](05-printing.md#thermal-printer-vevor)),
      and every barcode scanned with a phone. Do one per label type: outbound NL, BE, DE, 2-parcel, return.

## 2. Production account

- [ ] A **Production** Carrier Account is created with its own production credentials. Never reuse sandbox
      keys. The Sandbox account stays separate.
- [ ] **Test connection** OK.
- [ ] The **product map** matches the PostNL contract (each country, service and direction; returns only where
      the contract has them).
- [ ] **Shipping Settings**: **Enabled** on, *Default Account*, *Notify Role* has real users with e-mail
      addresses, an outgoing **Email Account** works (send a test e-mail), *Label* and *Log Retention* days
      follow the privacy policy.
- [ ] The **Shipping** workspace shows the five cards. The first digest arrives at 08:15 on a day with
      something to report.

## 3. Pilot

- [ ] Label a few days of real **NL** orders from ERPNext while the Shopify PostNL app still runs for Shopify
      fulfilment.
- [ ] ERPNext labels only Shipments created in ERPNext (from a Delivery Note). Orders fulfilled through the
      Shopify PostNL app don't get an ERPNext label, and vice versa. **Never print two labels for one order.**
      When a Delivery Note was shipped with the Shopify app, mark it **No shipment needed**.
- [ ] Check every day: the cards are at 0 or explained; Shipping Log failures are understood.
- [ ] Then BE and DE.

## 4. Webhooks and returns

- [ ] Webhooks: **not available** (PostNL Tracking Webhook v1 is unpublished, ADR-015). Tracking runs by
      polling. When PostNL publishes it, the webhook receiver is built and then turned on.
- [ ] Returns **on request** first (Carrier Account *Return Mode* `On request`, or per return), with the return e-mail
      template checked.
- [ ] Returns **in the box** only after PostNL confirms how in-the-box return labels are billed (charged on
      creation or on first scan; ADR-017).

## 5. The Shopify PostNL app stays

The Shopify PostNL app is **not** removed at go-live. Today nothing pushes fulfilment and tracking back to
Shopify from ERPNext. That needs a consumer app that subscribes to this app's events
(`shipping_event_handlers`, [Events](09-events.md)) and updates Shopify. The Shopify PostNL app can be removed
only when that consumer app is live and has run a pilot of its own.

## 6. After go-live: rotate the secrets

In the PostNL portal, create a new production API key once the pilot ends, update the Production Carrier
Account, run **Test connection**, then revoke the old key. Do the same for the sandbox key used during
development.

## Backup and restore

A restored copy must never poll, label or receive webhooks for production.

1. Take a backup: `bench --site <site> backup --with-files`.
2. Restore it to a **separate** site (the copy). Never restore over the live site.
3. **Before the copy's scheduler runs**, on the copy:
   ```bash
   bench --site <copy> execute shipping_integrations.install.prepare_restored_copy
   ```
   It turns Shipping Settings **Enabled** off, disables every Production Carrier Account, replaces every
   webhook secret with a random one and drops cached carrier tokens. It prints what it changed.
4. Check on the copy: **Enabled** is off, the Production account is disabled, and no new Shipping Log rows
   appear after 15 minutes.
5. If the copy is used for tests, give it a Sandbox account only.

Record the date of the restore test here: ________

## Uninstalling

`bench --site <site> uninstall-app shipping_integrations` removes the DocTypes, the workspace, the number cards
and the `si_` custom fields (they belong to the app's module), and the shipping roles' rules on Shipment.
Shipments keep their core fields. Take a backup first.

## Hardening checklist

| Item | Status | How it's checked |
|---|---|---|
| Every scheduler job deduplicated by `job_id` and guarded by *Shipping Settings → Enabled* | Done | Frappe dedupes scheduled jobs (`scheduled_job::<method>`); sweeps enqueue with `job_id` + `deduplicate`. `test_hardening.TestSchedulerJobs` runs every job with Enabled off. |
| Shipping User can't read Carrier Account, Shipping Log or Events | Done | `test_permissions.py` |
| No public URL to any label or return label | Done | Files are created private only; `test_hardening.TestPrivateFiles` checks every File of parcels and print runs. Return labels reach customers only as e-mail attachments. |
| Rate limit per account fits the PostNL contract; a 200-shipment bulk job stays under it | Done, with a caveat | PostNL publishes no numeric limit (ADR-008, ADR-019). Default 60 calls/minute; jobs wait for the next window. **Ask PostNL for the contract's limit** and set *Rate Limit per Minute* to match. |
| Load test: 200 shipments through the bulk action, no duplicates, all `LABELLED` or a clear reason | Done | `test_hardening.TestBulkLoad` (real HTTP client and rate limiter, scripted carrier) |
| `bench migrate` twice is idempotent | Done | `make migrate` run twice on dev and test; `test_install`, `test_hardening.test_number_cards_idempotent` |
| A fresh `install-app` works | Done | CI installs the app on a new site; `test_return_delivery.test_fresh_install_can_save_the_settings_defaults` |
| Uninstall leaves no broken hooks on core Shipment | Done | Custom fields belong to module Shipping, so uninstall removes them; `before_uninstall` removes the roles' Shipment rules (`test_hardening.TestUninstallAndRestore`) |
| Production and sandbox credentials separate | To do at go-live | Step 2 |
| Secrets rotated after go-live | To do after go-live | Step 6 |
| Backup + restore test; a restored copy doesn't poll or receive webhooks for production | Code done; **restore test to do** | [Backup and restore](#backup-and-restore) |
