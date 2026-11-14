# Products & services Dutch International (NL-EU & NL-Non EU)

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRnJlZmVyZW5jZSUyNTIwZGF0YSUyNTIwZnV0dXJlLXByb29mJTJGUHJvZHVjdENvZGVzSW50ZXJuYXRpb25hbFY0


# General Information

The Shipment v4 API can be used with a variety of PostNL International shipping products. The use of each shipping product must be agreed upon in a contract between
PostNL International and the customer. The request fields listed below must be included
in the relevant API requests.

Some products have additional business rules that must be followed.

Please note that it is not possible to combine service options from the
Dutch/Belgium domestic section with the services offered for packages/parcels destined
outside the Netherlands/Belgium.


# Standard business rules and required fields for all international Shipment products & services

There are standard business rules and required fields that apply to all international
Shipment products & services. For specific products and services there are additional
business rules and required fields. These are explained/indicated per product and service.

Please note that the standard business rules and required fields for domestic shipments
may differ from the international business rules. You can find the business rules and
required fields for these shipments on the respective pages.

**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso= ISO-2 countryCode in EU/Non-EU
* For the sender, address.companyName must always be provided; sender.contact.lastName is optional.
* For the receiver, either address.companyName, and/or contact.lastName must be provided.

**Standard Required fields**


 
 
 Group | 
 Description | 
 Required fields | 

 
 
 
 
 sender | 
 Customer identification | 
 
 
 * customerNumber

 * customerCode

 
 | 


 
 sender | 
 Full sender address details | 
 
 
 * sender.address.houseNumber

 * sender.address.postalCode

 * sender.address.city

 * sender.address.countryIso

 * sender.address.street

 * sender.address.companyName

 
 | 


 
 sender | 
 Sender contact details | 
 
 
 * sender.contact.email

 
 | 


 
 receiver | 
 Full receiver address details | 
 
 
 * receiver.address.houseNumber

 * receiver.address.postalCode

 * receiver.address.city

 * receiver.address.countryIso

 * receiver.address.street

 
 | 


 
 Receiver | 
 Receiver contact details | 
 
 
 * receiver.contact.firstName

 * receiver.contact.lastName

 
 | 


 
 shipmentType | 
 Type of shipment | 
 
 
 * shipmentType

 
 | 


 
 labelSettings | 
 Label settings to generate a label | 
 
 
 * labelSettings.outputType

 * labelSettings.resolution

 
 | 


 



**Barcode information**

3S and S10 barcodes are generated automatically.

For 3S barcodes only, refer to the Barcode API documentation if you want to request
a barcode separately. please find the necessary information here.

**Frontend solution**

Some products and services require the use of a frontend solution, such as the Locations API.
This is indicated for each product and service.

**Multicollo shipments**

Multicollo shipments are not allowed for international shipments.


# Destination EU

## Parcels EU

For all Parcel EU shipments, the 3S barcode is used for both Track & Trace and billing purposes.
Parcel EU is available to the following destinations: AT, BG, HR, CY, DK (1), EE, FI, FR (2),
DE, SI, GR, HU, IE, IT (3), LV, LT, LU, MT, CZ, PL, PT (4), RO, SK, ES (5), SE

1. Excluding Faroe Islands and Greenland
2. Including Monaco and Corsica; excluding Andorra
3. Excluding San Marino and Vatican City
4. Including Azores and Madeira
5. Including Balearic Islands. Excluding Canary Islands, Melilla and Ceuta

To recognize the Canary Islands (5):

Las Palmas has country code IC, and postal codes start with 35. Santa Cruz has country code IC and
zip codes start with 38. Melilla has country code EA, and postal codes starts with 52.

Parcels to the Canary Islands can only be sent with the Parcels Non-EU product: Ask your account manager
about the available options.

**Partner barcode (partnerBarcode)**

After successfully requesting an EU parcel label, the response should also include the
barcode of our last-mile partner who will deliver the parcel to the recipient.
This barcode (also known as “partnerBarcode”) can be used for tracking purposes. H
owever, be aware that it’s possible for the partner barcode to change while the parcel is still in
the Netherlands.


# EU Products

## Parcel EU Track & Trace


 
 
 Service name | 
 Description | 
 B2B | 
 B2C | 


 
 
 
 
 Parcel EU Track & Trace

 | 
 
 Parcel delivery within Europe with Track & Trace service that allows both sender and receiver to monitor shipments.

 | 
 
 ✓

 | 
 
 ✓

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* internationalShipmentData.bundle = “track_trace”
* receiver.type ="consumer" or receiver.type ="business"

## Parcel EU Insured


 
 
 Service name | 
 Description | 
 B2B | 
 B2C | 


 
 
 
 
 Parcel EU Insured

 | 
 
 Parcel delivery within Europe with Track & Trace service, allowing both sender and receiver 
 to monitor shipments, including proof of delivery and insurance coverage up to €50,-. 

 | 
 
 ✓

 | 
 
 ✓

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]

**Required fields**

* standard fields – see top section ‘Standard required fields’
* shipmentType = parcel
* internationalShipmentData.bundle = “insured”
* receiver.type =”consumer” or receiver.type =”business”

## Parcel EU Insured Plus


 
 
 Service name | 
 Description | 
 B2B | 
 B2C | 


 
 
 
 
 Parcel EU Insured Plus

 | 
 
 Parcel delivery within Europe with Track & Trace service, allowing both sender and receiver to 
 monitor shipments, including proof of delivery and insurance coverage up to €500,-.

 | 
 
 ✓

 | 
 
 ✓

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* internationalShipmentData.bundle = “insured_plus”
* receiver.type ="consumer" or receiver.type ="business"

## International Pickup Points

For some EU destinations, we offer pickup point service.
Countries currently include:

* Germany via Hermes (DE) - up to 25 kg, max. dimension 120cm
 (calculated on the basis of shortest and longest sides)
* Denmark via Bring (DK) - up to 20 kg, max. dimensions 120 x 60 x 60 cm
* Sweden via Bring (SE) - up to 20 kg, max. dimensions 120 x 60 x 60 cm
* France via Colis Prive (FR) - up to 20kg, max. length 100 cm, max. dimensions 150 cm
 (calculated on basis of length + width + height)

## Parcel EU Pickup Track & Trace


 
 
 Service name | 
 Description | 
 B2B | 
 B2C | 


 
 
 
 
 Parcel EU Pickup Track & Trace

 | 
 
 Parcel delivery with pickup service within Europe with Track & Trace that allows both sender and 
 receiver to monitor shipments.

 | 
 
 ✓

 | 
 
 ✓

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [DE,FR,DK,SE]
* A valid email address and mobile number must be provided. The mobile number is used as a
 fallback for the notifications.
* Either the consumer or our partner can select the pickup location.
 * Consumer:
 * Retrieve available locations through our Locations API. This works similarly as it does for Domestic (NL)
 pick-up points, but the countryCode differs per chosen destination. See our documentation for our
 Locations API for details regarding this frontend solution.
 * Partner:
 * Without using the field deliveryLocation.pickupLocationId, the pickup location will be selected when the
 shipment arrives in the country of destination. Pickup service is in this case triggered by internationalShipmentData.pudo = true. The pickup location will be based on the home address of the recipient,
 and the recipient will be informed about the selected pickup location via email and/or SMS. Using this
 notification it’s still possible to change the pickup location.

**Required fields**

* standard fields – see top section ‘standard required fields’
* receiver.type =”consumer”
* shipmentType = parcel
* internationalShipmentData.bundle = track_trace
* internationalShipmentData.pudo = true
* receiver.contact.email = filled in
* receiver.contact.mobileNumber = filled in

## Parcel EU Pickup Insured


 
 
 Service name | 
 Description | 
 B2B | 
 B2C | 


 
 
 
 
 Parcel EU Pickup Insured

 | 
 
 Parcel delivery with pickup service within Europe with Track & Trace, allowing both sender and 
 receiver to monitor shipments, including proof of delivery and insurance coverage up to €50,-.

 | 
 
 x

 | 
 
 ✓

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [DE,FR,DK,SE]
* You have the possibility to either let the consumer select a pickup location or to let our partner
 select the pickup location.
 * Consumer:
 * Retrieve available locations through our Locations API. This works similarly as it does for Domestic (NL)
 pickup points, but the countryCode differs per chosen destination. See our documentation for our
 Locations API for details regarding this frontend solution.
 * Partner:
 * Without using the field deliveryLocation.pickupLocationId, the pickup location will be selected when the
 shipment arrives in the country of destination. Pickup service is in this case triggered by internationalShipmentData.pudo = true. The pickup location will be based on the home address of the recipient,
 and the recipient will be informed about the selected pickup location via email and/or SMS. Using this
 notification it’s still possible to change the pickup location.

**Required fields**

* standard fields – see top section ‘standard required fields’
* receiver.type =”consumer”
* shipmentType = parcel
* internationalShipmentData.bundle = insured
* internationalShipmentData.pudo = true
* receiver.contact.email = filled in
* receiver.contact.email or receiver.contact.mobileNumber

## Parcel EU Pickup Insured Plus


 
 
 Service name | 
 Description | 
 B2B | 
 B2C | 


 
 
 
 
 Parcel EU Pickup Insured Plus

 | 
 
 Parcel delivery with pickup service within Europe with Track & Trace, allowing both sender and 
 receiver to monitor shipments, including proof of delivery and insurance coverage up to €500,-.

 | 
 
 x

 | 
 
 ✓

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [DE,FR,DK,SE]
* A valid email address and mobile number must be provided. The mobile number is used as a fallback
 for the notifications.
* You have the possibility to either let the consumer select a pickup location or to let our partner
 select the pickup location.
 * Consumer:
 * Retrieve available locations through our Locations API. This works similarly as it does for Domestic (NL)
 pick-up points, but the countryCode differs per chosen destination. See our documentation for our
 Locations API for details regarding this frontend solution.
 * Partner:
 * If deliveryLocation.pickupLocationId is not provided, the pickup location will be selected when the shipment arrives
 in the destination country. Pickup service is in this case triggered by internationalShipmentData.pudo = true.
 The pickup location will be based on the home address of the recipient, and the recipient will be informed about the
 selected pickup location via email and/or SMS. The recipient can still change the pickup location via the notification.

**Required fields**

* standard fields – see top section ‘standard required fields’
* receiver.type =”consumer”
* shipmentType = parcel
* internationalShipmentData.bundle = insured_plus
* internationalShipmentData.pudo = true
* receiver.contact.email = filled in
* receiver.contact.mobileNumber = filled in

## EU Mail & Packets

For International Mail & Packets, the following options are available to consumers:

* A Packet shipment - up to 2 kg, dimensions 90cm (calculated on basis of shortest and longest sides),
 longest side max. 60 cm
* A Letterbox shipment - up to 1 kg, max. dimensions 38 x 26,5 x 3,2 cm
* A Registered Letter - up to 2 kg, max. dimensions 38 x 26,5 x 3,2 cm

Read more about our international parcel solutions.

For an example API message of this product, view our example messages in the postman collection.

PostNL automatically provides you with the correct shipment label. Track & Trace and billing for all shipments
are based on the S10 barcode.

## Packet EU Untracked


 
 
 Service name | 
 Description | 


 
 
 
 
 Packet EU Untracked

 | 
 
 Packet delivery within Europe without Track & Trace service.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = packet
* internationalShipmentData.bundle = untracked

## Packet EU Track & Trace


 
 
 Service name | 
 Description | 


 
 
 
 
 Packet EU Track & Trace

 | 
 
 Packet delivery within Europe with Track & Trace service that allows both sender 
 and receiver to monitor the shipment.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = packet
* internationalShipmentData.bundle = track_trace

## Packet EU Insured


 
 
 Service name | 
 Description | 


 
 
 
 
 Packet EU Insured

 | 
 
 Packet delivery within Europe with Track & Trace service, allowing both sender and 
 receiver to monitor shipments, including proof of delivery and insurance coverage up to €50,-.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = packet
* internationalShipmentData.bundle = insured

## Letterbox EU Untracked


 
 
 Service name | 
 Description | 


 
 
 
 
 Letterbox EU Untracked

 | 
 
 Letterbox delivery within Europe without Track & Trace service.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = letterbox
* internationalShipmentData.bundle = untracked

## Letterbox EU Track & Trace


 
 
 Service name | 
 Description | 


 
 
 
 
 Letterbox EU Track & Trace

 | 
 
 Letterbox delivery within Europe with Track & Trace service that allows both sender and 
 receiver to monitor shipments.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = letterbox
* internationalShipmentData.bundle = track_trace

## Letterbox EU Insured


 
 
 Service name | 
 Description | 


 
 
 
 
 Letterbox EU Insured

 | 
 
 Letterbox delivery within Europe with Track & Trace service, allowing both sender and 
 receiver to monitor shipments, including proof of delivery and insurance coverage up to €50,-.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code from country within EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = letterbox
* internationalShipmentData.bundle = insured

## Registered Letter EU


 
 
 Service name | 
 Description | 


 
 
 
 
 Registered Letter International

 | 
 
 Registered mail provides the following extra guarantees. For important international mail 
 you receive a shipping receipt, Track & Trace code and signature for delivery.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver address.countryIso = [ISO-2 code for any EU country]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = letter
* services.registered = true


# Destination Rest of World

Parcels Non-EU and Rest of World shipments cover destinations outside the EU.
Please be aware of the specific exceptions as mentioned in the Parcels EU section.

## Parcel ROW Track & Trace


 
 
 Service name | 
 Description | 


 
 
 
 
 Parcel ROW Track & Trace

 | 
 
 Parcel delivery outside Europe with Track & Trace service that allows both sender and 
 receiver to monitor shipments.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* internationalShipmentData.bundle = track_trace
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* The following values are available for internationalShipmentData.transactionCode:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Parcel ROW Insured


 
 
 Service name | 
 Description | 


 
 
 
 
 Parcel ROW Insured

 | 
 
 Parcel delivery outside Europe with Track & Trace service, allowing both sender and 
 receiver to monitor shipments, including proof of delivery and insurance coverage up to €50,-.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* internationalShipmentData.bundle = insured
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* internationalShipmentData.transactionCode, the following types are possible:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Parcel ROW Insured Plus


 
 
 Service name | 
 Description | 


 
 
 
 
 Parcel ROW Insured Plus

 | 
 
 Parcel delivery outside Europe with Track & Trace service, allowing both sender and 
 receiver to monitor shipments, including proof of delivery and insurance coverage up to €500,-.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* internationalShipmentData.bundle = insured_plus
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* internationalShipmentData.transactionCode, the following types are possible:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Rest of World Mail & Packets

For International Mail & Packets, the following options are available to consumers only:

* A Packet shipment - up to 2 kg, dimensions 90cm (calculated on basis of shortest and longest sides),
 longest side max. 60 cm
* A Letterbox shipment - up to 1 kg, max. dimensions 38 x 26,5 x 3,2 cm
* A Registered Letter - up to 2 kg, max. dimensions 38 x 26,5 x 3,2 cm

Read more about our international parcel solutions.

For an example API message of this product, view our example messages in the postman collection.

PostNL automatically provides you with the correct shipmentlabel. Track & Trace and billing for all shipments are based on the S10 barcode.

## Packet ROW Untracked


 
 
 Service name | 
 Description | 


 
 
 
 
 Packet ROW Untracked

 | 
 
 Packet delivery outside Europe without Track & Trace service.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = packet
* internationalShipmentData.bundle = untracked
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* internationalShipmentData.transactionCode, the following types are possible:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Packet ROW Tracked


 
 
 Service name | 
 Description | 
 B2B | 
 B2C | 


 
 
 
 
 Packet ROW Tracked

 | 
 
 Packet delivery outside Europe with Track & Trace service that allows both sender and 
 receiver to monitor shipments.

 | 
 
 x

 | 
 
 ✓

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = packet
* internationalShipmentData.bundle = track_trace
* internationalShipmentData.customs
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* internationalShipmentData.transactionCode, the following types are possible:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Packet ROW Insured


 
 
 Service name | 
 Description | 


 
 
 
 
 Packet ROW Insured

 | 
 
 Packet delivery outside Europe with Track & Trace service, allowing both sender and 
 receiver to monitor shipments, including proof of delivery and insurance coverage up to €50,-.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = packet
* internationalShipmentData.bundle = insured
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* internationalShipmentData.transactionCode, the following types are possible:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Letterbox ROW Untracked


 
 
 Service name | 
 Description | 


 
 
 
 
 Letterbox ROW Untracked

 | 
 
 Letterbox delivery outside Europe without Track & Trace service.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = letterbox
* internationalShipmentData.bundle = untracked
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* internationalShipmentData.transactionCode, the following types are possible:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Letterbox ROW Tracked


 
 
 Service name | 
 Description | 


 
 
 
 
 Letterbox ROW Tracked

 | 
 
 Letterbox delivery outside Europe with Track & Trace service that allows both sender and 
 receiver to monitor shipments.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = letterbox
* internationalShipmentData.bundle = track_trace
* internationalShipmentData.customs.content
 * description
 * quantity
 * weight
 * value
 * countryOfOrigin
 * hsTariffNumber
* internationalShipmentData.transactionCode, the following types are possible:
 * 11 (Commercial Goods)
 * 21 (Returned Goods)
 * 32 (Commercial Sample)
 * 91 (Documents)
* internationalShipmentData.customs.handleAsNonDeliverable=”false” (advised)
* internationalShipmentData.customs.currency
* internationalShipmentData.customs.labelSignature
* One of receiver.contact.mobileNumber or receiver.contact.email
* For shipments to Norway it is mandatory to provide a VOEC number in the
 internationalShipmentData.customs.senderIdentification field.

## Registered Letter Rest of World


 
 
 Service name | 
 Description | 


 
 
 
 
 Registered Letter Rest of World

 | 
 
 Registered mail provides the following extra guarantees. For important international mail 
 you receive a shipping receipt, Track & Trace code and signature for delivery.

 | 


 



**Business rules**

* sender address.countryIso = NL
* receiver.address.countryIso=[ISO-2 code from country outside EU]
* items.barcode must be of type S10 and must be generated automatically without Barcode API.

**Required fields**

* standard fields – see top section ‘standard required fields’
* shipmentType = letter
* services.registered = true
