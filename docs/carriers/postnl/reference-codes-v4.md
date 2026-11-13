# Reference codes Future proof APIs

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRnJlZmVyZW5jZSUyNTIwZGF0YSUyNTIwZnV0dXJlLXByb29mJTJGUmVmZXJlbmNlQ29kZXNWNA


# Contact

Contains the contact information of a person. This can be included in either the receiver or sender
segment of the API request.


 
 
 Field name | 
 Description | 

 
 
 
 
 email | 
 The email address of the contact person | 


 
 firstName | 
 The first name of the contact person | 


 
 lastName | 
 The last name of the contact person. May also contain the full name if first name 
 and last name are not available separately. Mandatory if field companyName is empty | 
 
 mobileNumber | 
 The mobile number of the contact person | 


 




# Address

A postal address.


 
 
 Field name | 
 Description | 
 Example | 

 
 
 
 
 City | 
 A city is a recognized area within a particular country that has a common name | 
 's-Gravenhage | 


 
 countryIso | 
 A countryIso is a recognized ISO2 code for an area that has a common name | 
 NL | 


 
 houseNumber | 
 The houseNumber is an identifying indicator that identifies a particular building on a street or road | 
 3 | 


 
 houseNumberAddition | 
 A houseNumberAddition is an identifying indicator that identifies a particular 
 part of a building on a street or road in case there are multiple residents living at 
 the same address | 
 bis | 


 
 postalCode | 
 A postalCode is a code of letters and digits that identifies a geographical area 
 that is added to an address and is used by the postal service to sort mail | 
 2521CA | 


 
 street | 
 A street is an identifying name that is given to a street or road | 
 Waldorpstraat | 


 
 addressLine | 
 An addressLine is a combination of elements that identifies a specific address within a city. 
 It can only be used for a combination of street, houseNumber and (Dutch) houseNumberAddition.
 It's strongly recommended and preferred to use dedicated address fields (street, houseNumber and houseNumberAddition) 
 over the use of addressLine. The addressLine field should only be used when the complete address is 
 available as a single string and cannot be provided in separate fields.addressLine cannot be used in combination with 
 street, houseNumber and houseNumberAddition.
 PostNL is not liable for any incorrect parsing of address information provided through this field. | 
 Waldorpstraat 3 bis | 
 
 
 companyName | 
 Name of the company at this address. Mandatory if field "lastName" is empty. | 
 PostNL | 
 
 
 departmentName | 
 Name of the department at this address | 
 Finance department | 
 
 
 internationalAddressData | 
 Fields specific to international shipment addresses | 
 | 
 
 




# internationalAddress

Fields specific to international shipment addresses. Only available for EU and Non-EU destinations.


 
 
 Field name | 
 Description | 
 Example | 

 
 
 
 
 area | 
 Area of the address | 
 Area 51 | 


 
 Building name | 
 Building name of the address | 
 Main building | 


 
 Door code | 
 Door code of the address | 
 A1 | 


 
 floor | 
 Floor of the address | 
 | 


 
 region | 
 Region of the address | 
 California | 


 




# customerCode

The unique code to identify the customer, consisting of max. 4 letters. This code is
shown in your barcode and is linked to your API key and part of your API user credentials.
The customer code is shown on the invoice.


# customerNumber

The unique number to identify the customer. This number is linked to your API key and part of
your API user credentials. The customer number is shown on the invoice.


# deliveryLocation

Can be used to specify an alternative delivery location, overriding the receiver address.
Only used for products that support pickup at a PostNL location.


 
 
 Field name | 
 Description | 

 
 
 
 
 pickupLocationId | 
 The ID of the pickup location where the shipment should be delivered, for example a PostNL location or automated parcel locker. | 


 
 address | 
 The delivery address of the alternative delivery location | 


 




# returnOptions

The return options for the shipment. To be included in the request when generating
return labels for Label-in-the-box (LIB) returns via the Shipment v4 API.


 
 
 Field name | 
 Description | 

 
 
 
 
 returnBarcode | 
 This field contains the return barcode that will be used for the Label-in-the-Box. The return barcode 
 for label-in-the-box must be created using the Barcode API.
Only applicable to LIB shipments generated via the Shipment v4 API.
 | 


 
 returnPeriod | 
 The number of days the shipment can be returned to the sender: 35 days (default) or 100 days 
 (available via your PostNL account manager).
If 100 days is not applicable to your contract, or no contractual agreement 
 exists, a warning will be returned and the value will automatically default to 35 days.
 | 


 
 returnAddress | 
 The address to which the shipment can be returned.
Only applicable for label-in-the-box shipments.
 | 


 




# itemCount

The number of items (parcels) the shipment consists of, with a maximum of 50. A unique label and barcode will
automatically be generated for each item. Using this functionality activates the multicollo service.


# items

Details for each item in the shipment.


# barcode

The barcode of the item is a unique value.
Barcodes are automatically generated via the Shipment/Labelling API.

If you want to generate your own 3S barcode (domestic and BE shipments, e.g. 3SABCD123456789),
please consult our Barcode API documentation.

S10 barcodes for international shipments must be generated via the PostNL shipment/labelling APIs. (e.g. CC123456789NL).

(domestic en BE shipments, e.g. 3SABCD123456789)


# codingText

codingText for Letterbox Parcel+ Standard (48 hours) items is automatically generated via the Shipment
and Labelling APIs.

The codingText must be provided in confirm API, if obtained from the labelling API and pre-announced
at a later moment in time.


# dimensions

The dimensions of the shipment item. Mandatory for some items.

The length, width and height fields represent the dimensions in descending order, from the
longest to the shortest side. For example: shipment's official height is 700 mm, width 500 mm,
length 300 mm. The longest side (highest value) of 700 mm needs to be entered at Length.
Width value becomes 500 mm, Height value: 300 mm (the lowest). Entering the dimensions in the
wrong order may result in incorrect shipping labels and longer delivery times. The maximum dimensions
can be found in your PostNL contract.


 
 
 Field name | 
 Description | 
 Example | 

 
 
 
 
 height | 
 The shortest side of the shipment in millimeters (mm). | 
 101 | 


 
 length | 
 The longest side of the shipment in millimeters (mm). | 
 890 | 


 
 width | 
 The second longest side of the shipment in millimeters (mm). | 
 420 | 


 
 volume | 
 Volume of the shipment in cubic centimeters (cm³). Mandatory for Extra at Home (E@H) products. | 
 1144 | 


 
 weight | 
 Weight of the shipment in grams. An approximate weight is sufficient, as the actual weight 
 of every parcel is measured by PostNL during processing. | 
 210 | 


 




# customerReferences

This section is used to add your own references for the shipment.


 
 
 customerReferences | 
 Description | 

 
 
 
 
 shipmentReference | 
 Your own reference for the shipment. This value is used for identification and administration purposes and
 is visible on the shipping label.
For certain products and services, this field is mandatory; these requirements 
 are documented at the product level.
This field is shown on the invoice.
 | 


 
 shipmentRemark | 
 An additional remark for the shipment. Use this field to provide supplementary information related to the 
 shipment.
This field will be visible on the shipment label.
 | 


 
 costCenter | 
 Cost center of the shipment. This field will appear on your invoice and can be used for reporting and 
 cost allocation purposes.
For example, it allows you to distinguish between different shipment flows 
 or internal departments while using the same customer number and customer code.
 | 


 
 returnReference | 
 The return reference of the shipment. This field is visible on the shipment label and will appear on your invoice.

 Can only be used for label-in-the-box return shipments via the Shipment v4 or Labelling v4 + Confirm v4.
 | 


 
 itemCount | 
 The number of items in the shipment, with a maximum of 50. | 


 




# shipmentType

**Specifies the type of shipment.**

Please consult the PostNL service frameworks documentation for the allowed dimensions and
weights associated with each shipmentType enumeration value.


 
 
 Shipment Type | 
 Description | 
 Destinations | 
 Dimensions (lxwxh)* | 
 Max. weight | 

 
 
 
 
 Parcel | 
 Default shipment type for parcels. Can be combined with additional services. | 
 All destinations | 
 Max dimensions:
Length: 1780 mm
Width:780 mm
Height: 580 mm
 | 
 Suitable for machinable sorting: 23 kg. Not suitable for machinable sorting: 31,5 kg | 


 
 Letterbox | 
 Shipment type allowed for letterbox delivery, allowing delivery without recipient presence. 
 Depending on the delivery date or destination, this shipment type must be combined with specific services.
Note: Multicollo is not 
 supported for this shipment type. Each letterbox shipment must be submitted as a separate request to the Shipping 
 or Labelling webservice.
 | 
 All destinations | 
 38 × 26.5 × 3.2 cm | 
 2 kg | 


 
 Packet | 
 Packet shipment for small parcels. The sum of length, width, and height must not exceed 90 cm. 
 Length represents the longest side and must not exceed 60 cm. Maximum weight 2 kg.
Possible 
 to combine with additional services.
 | 
 EU and ROW | 
 L+W+H = max. 90 cm
L = max. 60 cm
 | 
 2 kg | 


 
 Letter | 
 Letter shipment for flat mail items such as correspondence or documents. This shipment 
 type is intended for non-commercial content and not for goods related to a sale. | 
 All destinations | 
 38 × 26.5 × 3.2 cm | 
 2 kg | 


 




# services

Overview of all available services. Please consult our product documentation for the description,
technical specification and the possible combinations of (multiple) services with our available
shipmentTypes per service.


 
 
 Services | 
 Description | 
 Example | 
 Destinations | 

 
 
 
 
 insuredValue | 
 The value of the shipment in EUR. Used to insure the shipment when provided. | 
 | 
 NL,BE | 


 
 deliveryWindow | 
 The delivery window service that can be used for the shipment.
Frontend solution: Timeframe API v4
 | 
 E.g. delivery before 10:00, 12:00 or 17:00. | 
 NL, BE | 


 
 statedAddressOnly | 
 When set to true, the shipment will only be delivered to the stated address. | 
 | 
 NL, BE | 


 
 returnWhenNotHome | 
 When set to true, the shipment will be returned to the sender when the shipment cannot be delivered to the stated address. | 
 | 
 NL, BE | 


 
 minimalAgeCheck | 
 The minimum age that the receiver must be to receive the shipment. | 
 18+ | 
 NL, BE | 


 
 deliveryConfirmation | 
 The type of confirmation that is required for the delivery, either a signature or a delivery code.

 Frontend solution: Confirm v4
 | 
 | 
 NL, BE | 


 
 adrLq | 
 When a contract exists for goods that have Limited Quantity hazardous materials then set this to true if this is an ADR LQ shipment. | 
 | 
 NL, BE | 


 
 registered | 
 When set to true, the shipment will be sent as a registered parcel or mail item. | 
 | 
 NL | 


 




# deliveryWindow

The delivery window service that can be used for the shipment. The shipment will be delivered within this
deliveryWindow.

Available services within deliveryWindow are evening and guaranteedBefore.


# Evening

Delivery option that can be offered to your customers in the checkout.
Please see all possible Evening service combinations at the Products & Service Dutch Domestic page.


 
 
 Service | 
 Description | 
 Destinations | 
 API | 

 
 
 
 
 evening | 
 The time window for evening delivery is from 17:30 - 22:00.
Only available for parcels and letterbox 24 hours. 
 Not available for letterbox - non-24 hours.
 | 
 NL | 
 Timeframe API v4 | 


 




# guaranteedBefore

If your customer needs the parcel the next day as soon as possible and/or guaranteed, you can
use the service guaranteedBefore. Please see all possible guaranteedBefore service combinations
on the Products & Service page.


 
 
 Options | 
 Description | 
 Destinations | 
 API | 

 
 
 
 
 10:00 | 
 Delivery guaranteed on working days before 10:00 | 
 NL | 
 Timeframe API v4 | 


 
 12:00 | 
 Delivery guaranteed on working days before 12:00 | 
 NL | 
 Timeframe API v4 | 


 
 17:00 | 
 Delivery guaranteed on working days before 17:00 | 
 NL | 
 Timeframe API v4 | 


 




# minimalAgeCheck

The recipient must be at least 18 years old. An ID check is required upon delivery.


 
 
 Options | 
 Description | 
 Destinations | 

 
 
 
 
 18+ | 
 The receiver must be at least 18 years old to receive the shipment. Identification is required 
 at handover and will be verified by PostNL. | 
 NL, BE | 


 




# duration

Specifies the delivery proposition for letterbox (24-hours or 48-hours).
Only available for shipmentType: letterbox.


 
 
 Options | 
 Description | 
 Destinations | 

 
 
 
 
 24hours | 
 24-hours delivery | 
 NL | 


 
 non24hours | 
 48-hours delivery | 
 NL | 


 




# deliveryConfirmation

The type of confirmation that is required for delivery of the shipment.
This can be either a signature of a delivery code. Please see all possible delivery confirmation service
combinations on the Products & Service pages.


 
 
 Options | 
 Description | 
 Destinations | 

 
 
 
 
 signature | 
 A signature is needed in order to receive the parcel. The receiver (or an adult in the household) will sign when the package arrives.

 Cannot be combined with deliveryCode, minimalAgeCheck, pickup at 
 PostNL location / APL or Label-in-the-box.
 | 
 NL, BE | 


 
 deliveryCode | 
 A delivery code is needed in order to receive the parcel. The service delivery code should always be combined with the service increased liability. | 
 NL, BE | 


 




# labelSettings

The information (type and orientation) used to generate a label.


# outputType

The file format of the label generated via the API.


 
 
 Options | 
 Description | 

 
 
 
 
 zpl | 
 Output format of the label.
Please make sure the resolution in the API request is aligned with the resolution of 
 your label printer.
The default resolution is 200 dpi. If you need a different resolution, please see ‘resolution’ for the available options.
 | 


 
 pdf | 
 Output format of the label | 


 
 gif | 
 Output format of the label
Please make sure the resolution in the API request is aligned with the resolution of your 
 label printer.
The default resolution is 200 dpi. If you need a different resolution, please see ‘resolution’ for the available options.
 | 


 
 jpg | 
 Output format of the label
Please make sure the resolution in the API request is aligned with the resolution of your 
 label printer.
The default resolution is 200 dpi. If you need a different resolution, please see ‘resolution’ for the available options.
 | 


 
 png | 
 Output format of the label
Please make sure the resolution in the API request is aligned with the resolution of your 
 label printer.
The default resolution is 200 dpi. If you need a different resolution, please see ‘resolution’ for the available options.
 | 


 




# pageOrientation

Orientation of the page the label is printed on: portrait or landscape. The default portrait.


 
 
 Options | 
 Description | 

 
 
 
 
 portrait | 
 Portrait orientation is vertical, where the height is greater than the width.
TPortrait is the default pageOrientation.
 | 


 
 landscape | 
 Landscape orientation is horizontal, with the width greater than the height. | 


 




# resolution

Optional and only applicable to output types zpl, gif, jpg and png.


 
 
 Options | 
 Description | 

 
 
 
 
 200 | 
 Resolution of the label that is returned in DPI.
200 is the default resolution.
 | 


 
 300 | 
 Resolution of the label that is returned in DPI | 


 
 600 | 
 Resolution of the label that is returned in DPI | 


 




# internationalShipmentData

Data necessary for international shipments (EU and Non-EU)


# pudo

A Boolean to indicate whether the last-mile carrier can send the parcel directly to a pickup location,
if you don’t offer international pudo locations in your checkout to be selected by the consumer.

The last mile carrier will send the shipment to a pickup location based on the home address of the recipient.


# bundle

The type of service bundle that is used for the shipment. Mandatory field for EU and Non-EU shipment.


 
 
 options | 
 Description | 
 Destination | 

 
 
 
 
 track_trace | 
 Bundle including Track and Trace. It provides real-time updates on the status, location, and 
 expected delivery of packages. Mandatory for EU and Rest of World (ROW) shipments. 
 Not available for domestic shipments. | 
 EU & Non-EU | 


 
 insured | 
 Bundle including Track and Trace and Insured shipping up to 50 euro | 
 EU & Non-EU | 


 
 insured_plus | 
 Bundle including Track and Trace and Insured shipping up to 500 euro | 
 EU & Non-EU | 


 




# customs

Mandatory segment for Non-EU shipments, where customs information is needed for the import or export of items.


# transactionCode

Specifies the type of shipment according to UPU code list 136. Mandatory for Non-EU shipments.
Provide the applicable Nature of Transaction code. PostNL only supports the below transactionCode:


 
 
 transactionCode | 
 Description | 
 Example | 

 
 
 
 
 11 | 
 Sale of goods | 
 An online retailer ships a customer's purchased items. | 


 
 21 | 
 Returned goods | 
 A customer returns a product for a refund or replacement. | 


 
 32 | 
 Commercial sample | 
 A manufacturer sends product samples to a potential business partner. | 


 
 91 | 
 Documents | 
 A company sends signed contracts or administrative paperwork. | 


 




# currency

The currency used for all values of the items in the customs section based on ISO3.
Must be currency from the country of the sender or receiver.


# handleAsNonDeliverable

Boolean that specifies if the shipment can be treated as abandoned or not when delivery was not successful.
When set to true, the shipment will be treated as abandoned and likely not be returned. If set to false,
the shipment will be returned to sender.


# senderIdentification

Use only when available. Is related to the ITMATT data and customs processing.
This is a registered identification of the sender in the country of the receiver.
Identification could speed up the customs process and reduce shipping time.

Currently only mandatory for Norway (VOEC-number).


# receiverIdentification

Use only when available. Is related to the ITMATT data and customs processing.
This is a registered identification of the receiver in the country of the receiver.
Identification could speed up the customs process and reduce shipping time.

Only use this reference number if the sender is registered in the country of destination.


# labelSignature

Base64-encoded GIF image of the signature that can be used to automatically sign the customs forms.
Preferably, use the name of the sender's company. An actual signature is also allowed.
The maximum image size must not exceed 280x60 mm (1058x226 pixels). A size of approximately 50% of the max
dimension is recommended. The encoded value can have a maximum size of 65536 characters and the
total request size must not exceed 200 KB. Requests exceeding this limit will be rejected and will
return an HTTP 404 error instead of a validation error.


# content

Array used to declare items in the shipment for customs purposes.


# associatedDocument

Fill in if applicable.


# associatedDocument.type

Strongly recommended for shipments outside of the EU.


 
 
 Option | 
 Description | 

 
 
 
 
 certificate | 
 Fill in if applicable. For specific items an export certificate is required, as proof that the item 
 complies with the sanitary regulations. This is mandatory for Parcel shipments in the category type Commercial Goods, 
 Commercial Sample and Returned Goods (Certificate, Invoice or License; at least 1 out of 3 must be selected). | 


 
 invoice | 
 For faster customs clearance, attach the invoice to the outside of the shipment.
This is mandatory for Parcel shipments in the category type Commercial Goods, Commercial Sample and Returned Goods (Certificate, Invoice or License; at least 1 out of 3 must be selected). | 


 
 license | 
 Mandatory for Parcel shipments in the category type Commercial Goods, Commercial Sample and Returned Goods 
 (Certificate, Invoice or License; At least 1 out of 3 must be selected). | 


 




# associatedDocument.number

Specifies the document for the associated document type. For example 12345.


# customsContent

Item declaration used for customs purposes. Each item in the shipment must be specified using all 6 properties.


 
 
 fields | 
 Description | 
 Example | 

 
 
 
 
 countryOfOrigin | 
 Country where the shipped item was produced based on ISO2 | 
 NL | 


 
 description | 
 Description of the shipped items | 
 T-shirts | 


 
 hsTariffNumber | 
 The Harmonized System number of the shipped item with 6, 8 or 10 characters | 
 610990 | 


 
 quantity | 
 Number of the items within the shipment. Cannot be negative | 
 2 | 


 
 value | 
 Fill the total value of the item(s) | 
 3,19 | 


 
 weight | 
 Total net weight of the item(s) in grams. Max weight allowed of 32000 | 
 450 | 


 




# receiver.type

Used to define the kind of receiver.

Only necessary for parcel shipments sent to EU countries.
Do not include this field for NL, BE or Non-EU shipments.


 
 
 Receiver Types | 
 Description | 
 Destination | 

 
 
 
 
 Consumer | 
 Residential delivery | 
 International only (EU) | 


 
 Business | 
 Business/commercial delivery | 
 International only (EU) | 


 




# Delivery Date

Date on which PostNL expects to deliver the shipment.


 
 
 Delivery Date | 
 Description | 
 Example | 

 
 
 
 
 Timeframe | 
 Timeframe in which PostNL expects to deliver the shipment. | 
 | 


 
 properties | 
 | 
 | 


 
 from | 
 Start of the timeframe (HH:mm:ss) | 
 | 


 
 until | 
 End of the timeframe (HH:mm:ss) | 
 | 


 
 sustainability | 
 Describes available sustainability codes | 
 00
01
02
03
 | 


 
 service | 
 The services that a user can use. | 
 | 


 
 ServiceType | 
 Describes available service types. | 
 daytime
evening
guaranteed before 10
guaranteed before 12
guaranteed before 17
 | 


 




# deliveryDate Request


 
 
 Required fields | 
 Description | 
 Example | 

 
 
 
 
 handoverDate | 
 The date on which the user hands over the shipment to PostNL before the cutoff time. Must be 
 today or a future date. If unsure, use tomorrow's date (today + 1). Format: yyyy-MM-dd. | 
 2026-03-10 | 


 
 receiverAddress | 
 The address of the receiver. | 
 | 


 
 customerCode | 
 The unique code to identify the customer. | 
 | 


 
 customerNumber | 
 The unique number to identify the customer. | 
 | 


 




# Responses

Error and warning codes. Please also check our error and warning code list.


 
 
 Responses | 
 Description | 

 
 
 
 
 200 | 
 OK | 


 
 200+ warning | 
 OK, but please check warning to see if additional action is needed | 


 
 400 (error) | 
 One or more business errors occurred (please check request on input mistakes) | 


 
 401 (error) | 
 Invalid API key (please check API key) | 


 
 403 (error) | 
 Forbidden | 


 
 404 (error) | 
 Not Found | 


 
 405 (error) | 
 Method not allowed | 


 
 429 (error) | 
 Too many requests (please retry) | 


 
 500 (error) | 
 Internal Server Error (please retry) | 


 
 503 (error) | 
 Service Unavailable (please retry) | 


 
 504 (error) | 
 Gateway Timeout (please retry) | 


 




# ShipmentResponse

The response of a successful shipment creation.


 
 
 ShipmentResponse | 
 Description | 

 
 
 
 
 traceID | 
 The identifier of this request within the PostNL landscape. | 


 
 warnings | 
 A list of warnings that occurred during the processing of the request, which are not blocking the request. | 


 




# ResponseItem

Properties of the item shown in the response. Depending on the chosen product and service combination,
certain properties are included in the response.


 
 
 | 
 Description | 
 Example | 

 
 
 
 
 shipmentReference | 
 The customer reference of the shipment, which is the same as the customer reference in the request | 
 1234567890 | 


 
 returnReference | 
 The customer reference of the return shipment, which is the same as the return reference in the request. | 
 987654321 | 


 
 returnBarcode | 
 The barcode of the return shipment, provided by the customer | 
 3SDEVC159487236 | 


 
 barcode | 
 The barcode of the shipment, generated or provided by the customer | 
 3SDEVC123456789 | 


 
 partnerId | 
 The ID of the selected last-mile partner | 
 PNL-01/B2B/MULTIPLE/Good | 


 
 partnerBarcode | 
 The barcode provided by the partner when a label is generated. | 
 05211234567890M | 


 
 codingText | 
 Routing code necessary for automated sorting of domestic letterbox shipments. Must match the 
 codingText inserted in Confirm API to ensure consistency between label and shipment. | 
 #X486T4C#51#1417# | 


 




# BadRequestResponse

The fields returned in a bad request response.


 
 
 BadRequestResponse | 
 Description | 
 Example | 

 
 
 
 
 type | 
 A URI reference that identifies the problem type according to RFC 9457 | 
 | 


 
 title | 
 A short, human-readable summary of the problem type | 
 | 


 
 status | 
 HTTP status code generated by the origin server | 
 | 


 
 errors | 
 An error object detailing the cause(s) of failure | 
 | 


 
 traceID | 
 The trace ID within the PostNL landscape of this request | 
 12345678-1234-1234-1234-123456789012 |
