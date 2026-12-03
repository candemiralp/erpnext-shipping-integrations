# Shipping integration for ERPNext

**Shipping Integrations** is an open-source Frappe app that creates carrier shipping labels directly from
**ERPNext**, starting with **PostNL** for parcels to the Netherlands, Belgium and Germany, through PostNL's
official APIs. It is built for shops that ship their own orders and want ERPNext to be the single place for
labels, printing, tracking and returns, without a separate shipping tool in between. It is carrier-neutral:
other apps can add carriers and subscribe to its shipping events.

## PostNL-koppeling voor ERPNext

Deze open-source Frappe-app maakt verzendlabels rechtstreeks vanuit ERPNext, te beginnen met PostNL, via de
officiële PostNL API's. Voor webwinkels die zelf verzenden naar Nederland, België en Duitsland:

- verzendlabel vanuit de pakbon (Delivery Note) met één klik, zonder over te typen;
- labels in één keer afdrukken op een thermische labelprinter (A6);
- labels annuleren en opnieuw afdrukken, met een volledig spoor van wie wat deed;
- track & trace automatisch bijgewerkt in ERPNext;
- retourlabels op verzoek of in de doos, en per e-mail naar de klant;
- een overzicht van wat aandacht nodig heeft, en een dagelijkse e-mail als er iets mis is.

## Features

- **Labels from the Delivery Note**: **Ship with carrier** creates the Shipment and its labels in one step;
  every problem is listed before anything reaches the carrier.
- **Shipping desk**: one report of every Delivery Note still to ship or print, with bulk ship and print.
- **Print runs**: many labels merged into one PDF for the thermal printer (A6), with who printed what and when.
- **Void and reprint**: void unused labels, reprint the stored label without a new barcode, duplicate a
  Shipment for a new label.
- **Tracking**: parcel status polled from the carrier, with a timeline on the Shipment and stalled parcels
  flagged.
- **Returns**: return labels on request or in the box (PostNL Return v4), e-mailed to the customer.
- **Events for other apps**: an outbox with at-least-once delivery, so marketplace or shop apps can push
  tracking back.
- **Reliable by design**: no label is requested twice, uncertain results are checked with the carrier before
  anything is sent again, every carrier call is logged with secrets masked, and the people who run it get a
  workspace, alerts and a daily e-mail when something needs a look.

The app depends only on ERPNext. It can't be installed next to `erpnext_shipping`: both write the same
Shipment fields.

## Requirements

Frappe / ERPNext v15, and a PostNL business account with an API key (Mijn PostNL Zakelijk).

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app --branch version-15 https://github.com/frappe/erpnext
bench get-app $URL_OF_THIS_REPO --branch main
bench --site $SITE install-app shipping_integrations
```

## Documentation

How to use and operate the integration, in the order you set it up:

1. [Connect a carrier](docs/usage/01-connect.md): roles, Carrier Account, Shipping Settings, Shipping Log
2. [Addresses](docs/usage/02-addresses.md): street and house number, Check for shipping
3. [Shipments and labels](docs/usage/03-shipments.md): Ship with carrier, label status, the shipping desk
4. [PostNL and other carriers](docs/usage/04-carriers.md): products, labels, tracking codes, External carrier
5. [Printing](docs/usage/05-printing.md): print runs and the thermal printer
6. [Void and reprint](docs/usage/06-void-reprint.md)
7. [Tracking](docs/usage/07-tracking.md)
8. [Returns](docs/usage/08-returns.md): on request, in the box, the return e-mail
9. [Events for other apps](docs/usage/09-events.md): the outbox, Retry and Mark done
10. [Monitoring and retention](docs/usage/10-monitoring.md): the Shipping workspace, alerts, the daily digest
11. [Cutover and release checks](docs/usage/11-cutover.md): smoke test, go-live, backup and restore, hardening

For developers: [hooks, the event, label and returns APIs, and adding a carrier](docs/usage/12-developers.md) \
Decisions and spec differences: [`docs/decisions.md`](docs/decisions.md) \
Carrier specs the adapters are checked against: [`docs/carriers/`](docs/carriers/)

## License

MIT
