# Void and reprint

Design: [ADR-013](../decisions.md#adr-013--void-and-reprint-story-08-2026-11-14).

## Void labels

**Shipment → Label → Void labels** (Shipping role and write permission on the Shipment) is for labels that
won't be used. Give a reason.

- Only while the label status is `LABELLED` and no parcel has been scanned by the carrier (`CREATED` or
  `PRE_ANNOUNCED`). A parcel the carrier has already scanned can't be voided: create a return instead
  ([Returns](08-returns.md)).
- Carriers that can void get a void call per parcel. Carriers that can't (PostNL, External) are voided here
  only, and the comment says to **destroy the printed labels**.
- When every parcel is voided, the Shipment shows *Labels voided*; its parcels leave open print runs (a Ready
  run goes back to Draft) and tracking stops.
- When the carrier refuses some parcels, the Shipment stays `LABELLED`, the comment lists them, and **Void
  labels** can be pressed again.
- Every attempt is in the Shipping Log (operation `label_void`).

## A new label after voiding

**Duplicate for new label** (on a voided Shipment) cancels the voided Shipment and opens a draft copy with the
same Delivery Notes, addresses and parcels. Check the parcels, submit, and create the label. The new Shipment
gets new tracking numbers; a voided number is never used again.

**Cancel** a Shipment only after its labels are voided ("Void the labels first").

## Reprint

**Reprint label** (parcel form, or **Reprint** in the Shipment's *Labels* section; read permission) opens the
stored label PDF again.

- It never asks the carrier for a new label, so the barcode stays the same.
- The print count goes up and a comment records who and when.
- Voided labels can't be reprinted.
- When the stored file is missing, it says so and notifies the Shipping Managers. Don't request a new label
  then: that creates a new barcode.

Voided label files stay until the retention cleanup ([Monitoring](10-monitoring.md#retention)), for the audit.
