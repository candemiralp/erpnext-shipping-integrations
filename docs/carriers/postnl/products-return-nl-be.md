# Return products & services Netherlands and Belgium

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRnJlZmVyZW5jZSUyNTIwZGF0YSUyNTIwZnV0dXJlLXByb29mJTJGUmV0dXJuJTI1MjBwcm9kdWN0cyUyNTIwJTI1MjYlMjUyMHNlcnZpY2VzJTI1MjBOZXRoZXJsYW5kcyUyNTIwYW5kJTI1MjBCZWxnaXVtJTI1MjBWNA

# General information Return

This page provides an overview of all available return products for the Netherlands and Belgium and is intended to
guide you during your integration.

You can send a return shipment to a business reply number in the Netherlands or to a return address in the
Netherlands or Belgium.

All return products have business rules that must be followed and required fields that must be included in the API request.

# Standard business rules and requirements for all return products

**Business rules**

* For the receiver, receiver.address.companyName must always be provided; receiver.contact.lastName is optional.
* For the sender (the consumer returning the parcel), sender.contact.email and sender.contact.mobileNumber are mandatory.
In addition, sender.contact.lastName must always be provided; sender.contact.firstName and sender.address.companyName are optional.
* Return shipments cannot be sent to a pickup point. They must always be sent to the customer's return address.
* Multicollo shipments are unavailable. Each return label is valid for one parcel only. A separate shipment must be created for each parcel.

**Standard Required fields:**

The table below lists the required fields for all return shipment requests. For return shipments, the receiver is the customer receiving
the returned parcel at the return destination (for example, the webshop), while the sender is the consumer returning the parcel.

Group
Description
Required fields

receiver
Customer identification

customerNumber
customerCode

receiver
Full receiver address details

receiver.address.houseNumber
receiver.address.postalCode
receiver.address.city
receiver.address.countryIso
receiver.address.street
receiver.address.companyName

sender
Full sender address details

sender.address.houseNumber
sender.address.postalCode
sender.address.city
sender.address.countryIso
sender.address.street

sender
Sender contact details

sender.contact.firstName
sender.contact.lastName
sender.contact.email
sender.contact.mobileNumber

labelSettings
Label settings that determine the return product

labelSettings.printMethod

returnOptions.domestic
Return period settings

returnOptions.domestic.returnPeriod

items
Unique return shipment barcode

items.barcode (only for label-in-the-box returns)

items
References for the return shipment

items.customerReferences.shipmentReference

**Return address types and requirements:**

Address type
Description
Required fields

Return to home address
A home address refers to the physical residential or business address of the recipient (customer). Not supported: business reply number or PO box.

Must be a valid address

Return to business reply number (Antwoordnummer)
A business reply number is an administrative address that allows consumers to return
mail or parcels free of charge to a business. The receiving business pays for
the incoming shipment(s). Not supported for Belgium addresses.

Must be a Dutch business reply number (Antwoordnummer)
The business reply number must be linked to a physical delivery address

**Barcode information**

Barcodes are automatically generated and returned in the API response. If you want to request a barcode yourself, please find the necessary information  here.

Please note that for label-in-the-box returns, a separate barcode must be requested via the Barcode API.

**Return period**

Two return periods are available. The standard return period is 35 days after pre-announcement:

* A return period of 35 days – standard
* A return period of 100 days – available on request via your PostNL account manager

The return period is not fully configurable. Only the supported values are accepted.

# Return Label types

PostNL supports three return label types: Return with digital Barcode, Single Label, and Label in the Box.
Depending on the selected label type, the return shipment must be digitally pre-announced using either
the Return v4 API or the Shipment v4 API.

## Return with digital barcode

Service
Description
Frontend solution
Multicollo

Return with digital barcode

A return product where a digital return barcode (ISO 128) is provided by the webshop to the consumer.
The consumer does not print a label.
After creating the return shipment, the consumer receives a digital barcode label from the webshop.
The consumer presents this barcode at a PostNL location, where the return label is printed on-site.

Return v4

No

**Business rules**

* Only share the digital ISO 128 barcode with the consumer, not the complete label.
* The digital ISO 128 barcode must be shared no earlier than 10 minutes after the API request is sent to PostNL
to ensure a smooth handover process
* The barcode is not linked to the outbound shipment.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* labelSettings.printMethod = “retailPrint”

## Single Label

Service
Description
Frontend solution
Multicollo

Single Label

A return label that must be printed by the consumer.
After a return label is generated, it is provided to the consumer via download or email.
The consumer prints the label and attaches it to the parcel before handover to PostNL.

Return v4

No

**Business rules**

* The barcode is not linked to the outbound shipment.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* labelSettings.printMethod = “consumerPrint”

## Label in the Box

Service
Description
API
Multicollo

Label in the Box

A return label is physically included in the outbound shipment.
The return label is generated as part of the outbound shipment.  The consumer can use this pre-printed
label when returning the parcel and does not need to print a return label.

Shipment v4
or
Labelling + Confirm v4

No

**Business rules**

* The barcode is linked to the outbound shipment.
* The return period starts when the outbound shipment is delivered to the consumer.
* It is necessary to generate a barcode via the Barcode API and to provide the generated barcode in the field
‘returnBarcode’.
* The barcode of the return shipment label is linked to the barcode of the outbound shipment label.

**Required fields**

* Standard fields of outbound parcel – see section 1.1 of  Dutch domestic or  BE products.
* returnOptions.returnBarcode = filled in
* returnOptions.returnAddress.city
* returnOptions.returnAddress.countryIso
* returnOptions.returnAddress.street
* returnOptions.returnAddress.houseNumber
* returnOptions.returnAddress.postalCode
* returnOptions.returnAddress.companyName

## Returns to an e-waste Business reply number (Antwoordnummer)

Description: PostNL offers the option to create a personalized business reply number linked to our
e-waste recycling partner. Our partner will process the e-waste returned by the consumer.

**Business rules**

* Only available in combination with Return with digital barcode and Single label.
* The barcode is not linked to the outbound shipment.
* The integration is the same as for business reply numbers in general.
* Dependent on type of return; please see applicable product.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* Dependent on type of return; please see applicable product

# Available return shipment routes

## Domestic

Address type
NL → NL
NL → BE

Return to home address

✓

✓

Return to business reply number

✓

x

✓ = address type – destination can be combined;
X = address type – destination can’t be combined

## Belgium

Address type
BE → BE
BE → NL

Return to home address

✓

✓

Return to business reply number

x

✓

✓ = address type – destination can be combined;
X = address type – destination can’t be combined
