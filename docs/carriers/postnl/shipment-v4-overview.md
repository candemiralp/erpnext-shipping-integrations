# Overview

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRlNoaXBtZW50VjQ


# Summary

* **Reason to Call**: Create a shipment, generate a unique barcode and label content, and manifest the shipment to PostNL in a single request.
* **Input**: Complete shipment data, including sender, receiver, parcel details, product selection, and optional services.
* **Output**: One or more shipping labels and the confirmed, manifested barcode plus shipment references.
* **Guidelines**: Review the APIs usage and functionality before starting your implementation.


# Swagger

* OpenAPI sandbox: [https://api-sandbox.postnl.nl/shipment/delivery/v4/labelconfirm?swagger](https://api-sandbox.postnl.nl/shipment/delivery/v4/labelconfirm?swagger)
* OpenAPI production: [https://api.postnl.nl/shipment/delivery/v4/labelconfirm?swagger](https://api.postnl.nl/shipment/delivery/v4/labelconfirm?swagger)


# Versioning

**v4**


 
 
 API | 
 Release date | 
 Status | 
 Release notes | 
 Schema changes | 
 Available as | 


 
 v4 | 
 April 2025 | 
 Current version | 
 See below | 
 - | 
 REST | 


 



**Supported products**

* Parcel NL
* Parcel BE
* Pickup at PostNL Location
* Parcel EU
* Parcel ROW
* Letterbox Parcel
* Packets

**Limitations**

* Return shipments are not supported, except for Label-in-the-Box returns.
