# Overview

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRlJldHVyblY0

# Summary

* **Reason to call**: Create return shipments and manifest the shipment to PostNL in a single request.
* **Input**: Complete return shipment data, including sender, receiver, shipment type, label settings, and optional return options such as domestic returns, international returns, or collection services.
* **Output**: One or more return labels, the confirmed and manifested barcode, shipment reference, and the manifested product and services.
* **Guidelines**: Review the APIs usage and functionality before starting your implementation.

# Swagger

* OpenAPI sandbox: [https://api-sandbox.postnl.nl/shipment/delivery/v4/return/generate?swagger](https://api-sandbox.postnl.nl/shipment/delivery/v4/return/generate?swagger)
* OpenAPI production: [https://api.postnl.nl/shipment/delivery/v4/return/generate?swagger](https://api.postnl.nl/shipment/delivery/v4/return/generate?swagger)

# Versioning

**v4**

API
Release date
Status
Release notes
Schema changes
Available as

v4
March 2026
Current Version
See below
      -
REST

**Supported products:**

* Cross-border returns between NL and BE
* Easy Return Service
* Collection Services

**Limitations**

* Separate label creation and manifestation is not supported. Label generation and manifestation occur in a single atomic request.
* ZPL output is not supported.
* Multicollo is not supported for one-way returns.
* bel-in-the-Box returns are not supported. Refer to Shipment v4 instead.
