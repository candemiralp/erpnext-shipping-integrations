# Products & services Dutch Domestic (NL-NL & NL-BE)

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRnJlZmVyZW5jZSUyNTIwZGF0YSUyNTIwZnV0dXJlLXByb29mJTJGUHJvZHVjdENvZGVzRHV0Y2hWNA


# General information Shipment

This page provides an overview of all available products and services and is intended to guide you
during your integration.

All shipping products have business rules that must be followed and required fields that must be included in the
API request.


# Standard business rules and required fields for all domestic Shipment products & services

There are standard business rules and required fields that apply to all domestic Shipment
products & services. For specific products and services there are additional business rules
and required fields. These are specified for each product and service.

Please note that the standard business rules and required fields for EU and the rest of the world (ROW)
shipments may differ from the standard domestic business rules. You can find the business rules
and required fields for these shipments on the respective pages.

**Business rules:**

* sender.address.countryIso = NL
* For the sender, address.companyName must always be provided; sender.contact.lastName is optional.
* For the receiver, either address.companyName, or both contact.firstName and contact.lastName
 must be provided.
* Do not use receiver.addressLine for receiver address details. Some Dutch street names contain numbers,
 which may lead to incorrect address parsing. ddress details of the receiver must be split into houseNumber,
 postalCode and street.

**Standard Required fields:**


 
 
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

 * labelSettings.pageOrientation

 * labelSettings.resolution

 
 | 


 



**Barcode information**

Barcodes are automatically generated and returned in the API response. If you want to
request a barcode yourself, please find the necessary information here.

**Frontend solution**

Some products and services require the use of a frontend solution, such as the Locations API or Timeframe API.
This is indicated per product and service.

**Multicollo shipments**

A multicollo shipment consists of two or more parcels. For each product and service combination, the table indicates
whether multicollo is supported.

**Postman collection**

For every possible product and service combination, examples are available in our Postman collection.


# Product & Service Dutch domestic v4

## Standard shipment


 
 
 Product | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Standard shipment

 | 
 
 Parcel within the Netherlands without any extra services

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel

## Signature on delivery


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Signature on delivery

 | 
 
 The recipient, or an adult in the household, will sign on a handheld device when the parcel arrives

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.deliveryConfirmation = signature
* Depending on the combination with other services, additional fields might need to be added.
 Please view our Postman collection for examples.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Signature on Delivery

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Signature on delivery + Stated address only 

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Signature on delivery + Stated address only + Return when not at home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 


 
 Signature on delivery + Return when not at home 

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Stated address only


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Stated address only 

 | 
 
 With this service, the shipment won’t be delivered to neighbours or any other alternative location around the 
 home address that can be configured by the receiver, such as the safe place options

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.statedAddressOnly = true
* Depending on the combination with other services, additional fields might need to be added.
 Please view our Postman collection for examples.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Stated address only

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Stated address only + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Stated address only + Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Stated address only + Signature on delivery + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Return when not home


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Return when not home

 | 
 
 With this service, shipments will be returned if the recipient is not at home

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.returnWhenNotHome = true
* Depending on the combination with other services, additional fields might need to be added.
 Please view our Postman collection for examples.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Return when not home + Stated address only

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Return when not home + Stated address only + Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Return when not home + Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Return when not home + Increased liability

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Delivery code at the door (with increased liability)


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 DeliveryCode

 | 
 
 A Delivery Code is a unique 3-digit code used to securely hand over valuable packages at the door.
 It confirms the recipient personally accepted the delivery.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* services.deliveryConfirmation = deliveryCode can only be used in combination with
 services.insuredValue = (liability amount)
* The delivery code:
 * Will be available on the day of delivery
 * Is valid for a limited time only
 * Is sent directly to the recipient
* A valid email address must be provided
* It is highly recommended to provide the mobile number, as this is used as a fallback
 if the delivery code cannot be delivered by email. Please note that if you do not provide
 a mobile number, no fallback method is available to retrieve the 3-digit code.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* receiver.contact.email = filled in
* services.deliveryConfirmation = deliveryCode
* services.insuredValue = (liability amount)

**Highly recommended fields**

* receiver.contact.mobileNumber = filled in

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Delivery code + Increased liability

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Increased liability


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Increased liability

 | 
 
 Increased liability insures your package against loss or damage up to €5,000. 
 Compensation is only paid if there's proof that PostNL accepted the package at a sorting center.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* services.insuredValue = (liability amount)
* By default, “Signature on delivery” will be included as standard part of the handover process, unless you combine this product with the service deliveryCode, than a three-digit code is part of the handover process and replaces the signature.
* The insured amount must not exceed €5,000 and is selected in tiers:
 * €1–€100
 * €101–€250
 * €251–€500
 * €501–€5,000 (in increments of €500 within this tier)

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.insuredValue = (liability amount)
* Depending on the combination with other services, additional fields might need to be added.
 Please view our Postman collection for examples.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Increased liability (with signature)

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Increased liability + Delivery code

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Increased liability (with signature) + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Increased liability (with signature) + Age check

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Age check


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Age check

 | 
 
 This service lets you securely handle confidential or age-restricted deliveries. The deliverer will 
 check the recipient’s ID upon delivery.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* By default, “Signature on delivery” will be included as part of the handover process.
* If the shipment is a home delivery, it will be processed as a Stated Address Only shipment. It will therefore
 not be delivered to a neighbour or an alternative location configured by the recipient, such as a safe place.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.minimalAgeCheck = 18+

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 


 
 
 
 
 Age check

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 
 
 Age check + Increased liability (with signature)

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 
 
 Age check + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 
 
 Age check + Return when not home + Increased liability (with signature)

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Guaranteed before


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Guaranteed before

 | 
 
 If your customer needs their parcel at a guaranteed time on the next working day, 
 use the Guaranteed Before service. You can choose from: 10:00, 12:00 or 17:00.

 | 
 
 Timeframe API

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* A valid email address must be provided.
* The receiver address must be eligible for this service. Verify the eligibility using the
 Timeframe API.
* Make sure to pre-announce on time – without it, the parcel won’t be processed as guaranteed.
 Late handovers may lead to delivery the next day/evening instead.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* receiver.contact.email = filled in
* handoverDate = date of handover to PostNL
* services.deliveryWindow.guaranteedBefore = 10:00, 12:00 or 17:00
* Depending on the combination with other services, additional fields might need to be added.
 Please view our Postman collection for examples.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Evening | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Guaranteed before

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Stated address only

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Delivery code (with increased liability)

 | 
 


 | 
 


 | 
 


 | 
 


 | 
 


 | 
 


 | 


 
 
 Guaranteed before + Stated address only + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Stated address only + Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Stated address only + Signature on delivery + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Increased liability (with signature) + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Signature on delivery + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Guaranteed before + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Evening delivery


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Evening delivery

 | 
 
 With the Evening Delivery service, PostNL delivers parcels Monday to Friday between 5:30 PM and 10:00 PM.

 | 
 
 Timeframe API

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* A valid email address must be provided.
* The receiver address must be eligible for this service. Verify the eligibility using the
 Timeframe API.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* receiver.contact.email = filled in
* handoverDate = date of handover to PostNL
* services.deliveryWindow.service = evening
* Depending on the combination with other services, additional fields might need to be added.
 Please view our Postman collection for examples.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up PostNL location | 
 Pick up at Parcel Locker | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Evening delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Increased liability (with signature)

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Stated address only

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Stated address only + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Stated address only + Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Stated address only + Signature on delivery + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Increased liability (with signature) + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Signature on delivery + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 
 
 Evening delivery + Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Pick up at PostNL location


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Pick up at PostNL location

 | 
 
 With the delivery option Pickup, your customers can choose a pickup point to pick up 
 their parcels

 | 
 
 Locations API

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* A valid email address must be provided.
* The nearest Pick up PostNL location must be retrieved from the Locations API using
 the customer’s postcode or coordinates. The selected Pick up PostNL location ID must be
 included in the Shipment API request.
* The standard handover process for shipments collected at a PostNL location includes a
 signature from the consumer

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* pickupLocationId = filled in
* receiver.contact.email = filled in

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Pick up at PostNL location

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 


 
 
 Pick up at PostNL location + Increased liability (with signature)

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Pick up at PostNL Parcel Locker


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Pick up at PostNL Parcel Locker

 | 
 
 With the delivery option Pickup, your customers can choose an automated parcel locker 
 to pick up their parcels.
Recipients will receive a locker code when the parcel can be 
 picked up from the parcel locker. 

 | 
 
 Locations API

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* A valid email address must be provided to send the locker code to the recipient.
* We recommend providing a mobile number, as this will be used as a fallback if the locker code
 cannot be delivered by email.
* The nearest Pick up PostNL Parcel Locker must be retrieved from the Locations API using the
 customer’s postcode or coordinates. The ID of the selected Pick up PostNL Parcel Locker must be
 included in the Shipment API request.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* pickupLocationId = filled in
* receiver.contact.email = filled in

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL Location | 
 Evening | 
 Guaranteed before | 
 Dangerous good – LQ | 
 Age check | 


 
 
 
 
 Pick up at Parcel Locker

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 
 
 x

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Dangerous Goods


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Dangerous Goods

 | 
 
 This service supports Dangerous Goods (ADR) shipments under a statutory exemption.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* This service can be applied to all domestic (NL – NL) shipment combinations.
* Transport is subject to specific conditions and is only allowed if you have a special business
 contract with PostNL Pakketten.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.adrLq = true
* Field shipmentReference must be filled with ADR/LQ (possibly followed by your own
 customer reference). This option can be used in combination with all domestic products.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL Location | 
 Pick up at Parcel Locker | 
 Evening | 
 Guaranteed before | 
 Age check | 


 
 
 
 
 Dangerous goods

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Letterboxparcel+ (Brievenbuspakje+) (24 hours)


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Letterboxparcel+ (Brievenbuspakje+) (24 hours)

 | 
 
 This product allows you to send a shipment that fits through the recipient's letterbox 
 and share shipping status information during the shipment process.
Delivery in 24 hours.

 | 
 
 n/a

 | 
 
 No

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* Letterboxparcels+ 24 hours are processed in our parcel delivery network and delivered the
 day after handover to PostNL.
* Maximum dimensions for letterboxparcels are 38 × 26.5 × 3.2 cm
* Maximum weight is 2 kg

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = letterbox
* services.deliveryWindow.duration = “24hours”

## Letterboxparcel+ (Brievenbuspakje+) (48 hours)


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Letterboxparcel+ (Brievenbuspakje+) (48 hours)

 | 
 
 With this product you will have the possibility to send a shipment that fits into the mailbox of 
 your customers and share shipping status information during the shipment process.
Delivery in 48 hours.

 | 
 
 n/a

 | 
 
 No

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* Maximum dimensions for letterboxparcels are 38 x 26,5 x 3,2 cm
* Maximum weight is 2 kg
* Letterboxparcels+ 48 hours are processed in our mail delivery network and delivered within
 48 hours after handover to PostNL
* A coding line is generated and added to the label of your letterboxparcel+ standard.
 A coding line is a readable line of text, consisting of letters and numbers. It is printed on
 all postal items that are processed via our mail delivery network.
 * Which parameters is the coding line based on?
 It is based on the parameters handover date and address of the receiver, therefore it can
 change over time.
 * Why is the coding line important? 
 With a coding line, our machines and employees can prepare each postal item and ensure that
 it is sorted for the correct delivery area.
 * How do I know a correct coding line is generated?
 Example of a correct coding line: #X301V6B#56#0102#
 * How do I know an incorrect coding line is generated?
 There are two types of coding lines the API can default to:
 * #000N0N#00#0000#: a ‘N0N’ coding line. This occurs if no proper coding rule is issued within
 the process before the labelling process continues
 * #0000X0X#00#0000#: a ‘X0X’ coding line. This can be caused by a foreign address, an address that
 is unknown to PostNL, the presence of a PostNL service at that address (eg., moving service) or
 an incorrect use of the handover date
* Make sure that single coding text requests are made with a minimum interval of 200 milliseconds
 between service calls.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* handoverDate = date of handover to PostNL
* shipmentType = letterbox
* services.deliveryWindow.duration = “non24hours”

## Registered letter


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Registered letter

 | 
 
 This offers you the ability to make sure that confidential mail transactions can be secure

 The recipient, or an adult in the household, needs to sign before receiving the letter.

 | 
 
 n/a

 | 
 
 No

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* Maximum dimensions for letterboxparcels are 38 × 26.5 × 3.2 cm
* Maximum weight is 2 kg
* Registered letters have a standard insurance amount of €50,-
* If the receiver is not home, PostNL will leave a physical notification and the letter will be
 diverted to a PostNL retail location where it will be held for 14 days
* Can only be used after consulting your PostNL accountmanager

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = letter
* registered=true

## Registered letter with ID check


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Registered letter with ID check

 | 
 
 This offers you the ability to make sure that confidential mail transactions are only handed 
 over to the intended recipient of the letter.
So, if you have letter(s) where identification 
 is required, it is possible to let the deliverer check the ID of the receiver.

 | 
 
 n/a

 | 
 
 No

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* Maximum dimensions for letters are 38 x 26,5 x 3,2 cm
* Maximum weight is 2 kg
* If the receiver is not home PostNL will leave a physical notification and the letter
 will be diverted to a PostNL retail location where it will be held for 14 days
* Can only be used after consulting your PostNL account manager

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = letter
* registered=true
* services.minimalAgeCheck = “18+”

## Registered letter insured


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Registered letter insured

 | 
 
 This offers you the ability to send (confidential) letter(s) with an insured amount up to €5,500

 | 
 
 n/a

 | 
 
 No

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = NL
* Maximum dimensions for letters are 38 x 26,5 x 3,2 cm
* Maximum weight is 2 kg
* If the receiver is not home PostNL will leave a physical notification and the letter
 will be diverted to a PostNL retail location where it will be held for 14 days
* The insured amount must not exceed €5,500 and is selected in tiers:
 * €1–€100
 * €101–€250
 * €251–€500
 * €501–€5,500 (in increments of €500 within this tier)
* Can only be used after consulting your PostNL account manager

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = letter
* registered=true
* services.insuredValue = (liability amount)


# Product & Service Netherlands to Belgium v4

## Standard shipment


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Standard shipment

 | 
 
 A standard parcel shipment from the Netherlands to Belgium 

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel

## Signature on delivery


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Signature on delivery

 | 
 
 The recipient, or an adult in the household, will sign on a handheld device when the parcel arrives.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.deliveryConfirmation = signature

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL Location | 
 Pick up at Parcel Locker | 
 Dangerous good – LQ | 


 
 
 
 
 Signature on delivery

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 
 
 Signature on delivery + Increased liability

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Stated address only


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Stated address only

 | 
 
 With this service, the shipment won’t be delivered to neighbours or any other alternative location, 
 including the safe place options configured by the receiver.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.statedAddressOnly = true

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL Location | 
 Pick up at Parcel Locker | 
 Dangerous good – LQ | 


 
 
 
 
 Stated address only

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Return when not home


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Return when not home

 | 
 
 With this shipping option, orders will be returned if the recipient is not at home.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.returnWhenNotHome = true

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL Location | 
 Pick up at Parcel Locker | 
 Dangerous good – LQ | 


 
 
 
 
 Return when not home

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Delivery Code (with increased liability)


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Delivery Code (with increased liability)

 | 
 
 A Delivery Code is a unique 3-digit code used to securely hand over valuable packages at the door. 
 It confirms that the recipient personally accepted the delivery.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE
* services.deliveryConfirmation = deliveryCode can only be used in combination with
 services.insuredValue = (liability amount)
* The delivery code:
 * Will be available on the day of delivery
 * Is valid for a limited time only.
 * Is sent directly to the recipient.
* A valid email address must be provided.
* It is highly recommended to provide the mobile number, as this is used as a fallback
 if the delivery code cannot be delivered by email. Please note that if you do not provide
 a mobile number, no fallback method is
 available to retrieve the 3-digit code.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* receiver.contact.email = filled in
* services.deliveryConfirmation = deliveryCode
* services.insuredValue = (liability amount)

**Highly recommended fields**

* receiver.contact.mobileNumber = filled in

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL Location | 
 Pick up at Parcel Locker | 
 Dangerous good – LQ | 


 
 
 
 
 Delivery Code

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Increased liability


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Increased liability

 | 
 
 Increased liability insures your package against loss or damage up to €5,000. 
 Compensation is only paid if there's proof that PostNL accepted the package at a 
 sorting center 

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE
* By default, “Signature on delivery” will be included as standard part of the handover process, unless you combine this product with the service deliveryCode, than a three-digit code is part of the handover process and replaces the signature.
* The insured amount must not exceed €5,000 and is selected in tiers:
 * €1–€100
 * €101–€250
 * €251–€500
 * €501–€5,000 (in increments of €500 within this tier)

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.insuredValue = (liability amount)

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL Location | 
 Pick up at Parcel Locker | 
 Dangerous good – LQ | 


 
 
 
 
 Increased liability

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 x

 | 
 
 ✓

 | 


 
 
 Increased liability + Delivery code

 | 
 
 ✓

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Pick up at PostNL location


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Pick up at PostNL location

 | 
 
 With the delivery option Pick up, your customers can choose a pickup point to 
 pick up their parcels.

 | 
 
 Locations API

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE
* A valid email address must be provided.
* The nearest Pick up PostNL location must be retrieved from the Locations API using
 the customer’s postcode or coordinates. The selected Pick up PostNL location ID must
 be included in the Shipment API request.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* receiver.contact.email = filled in
* pickupLocationId = filled in

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at Parcel Locker | 
 Dangerous good – LQ | 


 
 
 
 
 Pick up at PostNL location

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Pick up at Parcel Locker


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Pick up at Parcel Locker

 | 
 
 With the delivery option Pickup, your customers can choose an automated parcel locker to pick up their parcels.

 Recipients will receive a locker code when the parcel can be picked up from the parcel locker.

 | 
 
 Locations API

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE
* A valid email address must be provided to send the locker code to the recipient.
* We recommend providing a mobile number, as this will be used as a fallback
 if the locker code cannot be delivered by email.
* The nearest Pick up PostNL Parcel Locker must be retrieved from the Locations API
 using the customer’s postcode or coordinates. The ID of the selected Pick up PostNL Parcel Locker
 must be included in the Shipment API request.

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* receiver.contact.email = filled in
* pickupLocationId = filled in

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL location | 
 Dangerous good – LQ | 


 
 
 
 
 Pick up at Parcel Locker

 | 
 
 x

 | 
 
 x

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;




## Dangerous Goods


 
 
 Service | 
 Description | 
 API | 
 Multi collo | 


 
 
 
 
 Dangerous Goods

 | 
 
 This service supports Dangerous Goods (ADR) shipment under a statutory exemption.

 If you're interested in offering this service, please contact your PostNL account manager.

 | 
 
 n/a

 | 
 
 Yes

 | 


 



**Business rules**

* sender.address.countryIso = NL
* receiver.address.countryIso = BE
* This service can be applied to all NL – BE shipment combinations

**Required fields**

* Standard fields – see top section ‘standard required fields’
* shipmentType = parcel
* services.adrLq = true
* Field Reference must be filled with ADR/LQ (possibly followed by your own customer reference).
 This option can be used in combination with all domestic products.

**Options and combinations with other products & services**


 
 
 Service name | 
 Delivery at home | 
 Pick up at PostNL location | 
 Pick up at Parcel Locker | 


 
 
 
 
 Dangerous Goods

 | 
 
 ✓

 | 
 
 ✓

 | 
 
 ✓

 | 


 




✓ = services can be combined;

X = services can’t be combined;
