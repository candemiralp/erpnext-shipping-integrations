# Printing

Design: [ADR-011](../decisions.md#adr-011--print-runs-story-07-2026-11-14).

A **Shipping Print Run** merges many labels into one PDF, so a whole batch prints in one dialog on the thermal
printer, and each parcel records when it was printed and by whom. Shipping User and Manager.

## A print run

1. **Start a run.**
   - From a Shipment: **Print labels** (its unprinted labels).
   - From the Shipment list: select Shipments, **Actions → Create print run**.
   - From the shipping desk: **Print selected** ([Shipments and labels](03-shipments.md#shipping-desk-delivery-notes-to-ship)).
   - Or create a run and use **Add all unprinted labels** (every unprinted, non-voided label of the company).
2. **Build PDF** checks every label and merges them in the run's order, pages unchanged. Runs of more than 20
   labels are built in the background. With **Include Return Labels**, an in-the-box return label follows its
   outbound label ([Returns](08-returns.md#in-the-box)).
3. **Open / Print** opens the merged PDF. Print it at 100% scale (see below).
4. **Mark as printed** records the time and the user on the run and on every parcel. A printed run is final.

| Run status | Meaning |
|---|---|
| Draft | Parcels can be added and removed. |
| Ready | The PDF is built. |
| Printed | Marked as printed; final. |
| Failed | A label is missing, unreadable or the wrong size. The comment names each parcel and the reason. Fix it, or remove the parcel (only a Draft run can change), and build again. |

- **Reprints**: a label that was printed before is only accepted in a run with **Reprint** ticked. Such parcels
  are marked as reprints in the run, and **Mark as printed** comments on each of them.
- A parcel can be in only one open (Draft or Ready) run. Delete a run you don't need to free its parcels.
  Printed runs can be deleted only by a Shipping Manager.
- Shipping Users see every run but change and delete only their own.

## Thermal printer (VEVOR)

- Driver paper size **100x150 mm (4x6")**, scale **100% / actual size** (never "fit to page"), browser margins
  **none**, headers and footers **off**.
- PostNL labels are **A6 (105 × 148 mm)**: on 100 mm paper about 2.5 mm is cut off each side. Check a test
  print: the whole barcode and address must be on the label. Test-scan the first label of each new label
  format with a phone.
- Labels must be A6 portrait within 3 mm; any other size fails the print run, so a label is never scaled.
