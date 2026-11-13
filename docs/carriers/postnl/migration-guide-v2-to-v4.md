# Future-Proof API's migration guide

Source: /#/http/x-redirect/cGFnZSUzQWVtYS1nZXR0aW5nLXN0YXJ0ZWQlMkZGdXR1cmUtUHJvb2YlMjUyMEFQSSUyNTI3cyUyNTIwbWlncmF0aW9uJTI1MjBndWlkZQ

This guide is intended for customers migrating their existing PostNL API v2 integration to the new future-proof API v4. This guide describes the key differences between API v2 and API v4 that should be considered when migrating from v2 to v4.

This includes functional changes, field names, and changes to the underlying logic of the APIs.

Below, you will find the key differences listed by domain and then by API. It is possible that the same differences are listed for multiple APIs.

The new APIs also apply stricter validation for the use of camelCasing, field names, and field values. This results in more consistent behavior, fewer errors, less maintenance, and faster implementation.


# General changes

## First name, last name and company name

Either the lastName or companyName fields must be completed. The firstName field is not mandatory, but we recommend distributing all data correctly across the different fields and filling in all name fields as completely as possible.

When it is not possible to split first and last names, we expect the lastName field to contain both first and last names.

## Validation & error handling

In v4, validation follows a fixed sequence:

1. **Authorization:** Validation of the combination of the customer number, customer code, and API key.
2. **OAS:** Validation of the request against the defined field names, field constraints, and request structure.
3. **Business ruling:** Validation of the content of the fields. For example: validation of the selected product or the product and service combinations, optionally in combination with the destination. If multiple business rule errors have occurred, we only display the first error encountered by the API. Once this is resolved, a second call will encounter the next error and show it in the response.

The API always returns the error from the **first failed validation step**.

In cases where an API request contains both an authorization error and a business rule error, the API will initially return only the authorization error. Once the authorization issue has been resolved, any business rule errors will be returned in a subsequent request.

## camelCase Standard

In v4, camelCase notation is used. The API request will also be validated against this.

This ensures more consistent field names, better readability, and more reliable validation. Field values have their own format. In the OAS, schema names are written in PascalCase.

## ShipmentType

Both the v2 and v4 APIs have a field called ShipmentType, but the field serves a different purpose in each version. The meaning of ShipmentType shipmentType in both versions is explained below.


 
 
 | 
 shipmentType v2 | 
 shipmentType v4 | 

 
 
 
 
 API Usage | 
 Used for international shipments in the customs segment. It specifies what the shipment contains. | 
 Used in v4 APIs to determine the type of shipment and how it is processed within the PostNL network. | 


 
 Examples of values | 
 Commercial goods or samples, documents, gifts, and similar shipment contents. In v4, these values are specified using the transactionCode field. | 
 parcel, letterbox, packet | 


 




# Checkout APIs

The Checkout, DeliveryDate, Timeframe and Locations APIs fall under this domain.

## Mandatory identification fields

The customerNumber and customerCode fields are mandatory in all v4 APIs. While these fields were not required in API v2, they now form the basis for identifying API requests.

This enables API requests to be unambiguously linked to the correct contracts, making it easier to analyze and resolve any issues. The use of these mandatory identification fields contributes to more reliable authentication and a more efficient support process. It also means that if you have multiple customer numbers and/or customer codes, you must use the correct combination of customer number and customer code for each request.

## No successor to Checkout v1

There is no v4 replacement for **Checkout v1**. The Checkout V1 combines the functionality of the DeliveryDate v2, Timeframe v2 and Location v2 API. Its functionality has been distributed across the following v4 APIs:

* Timeframe API v4
* Locations API v4

This requires a different integration approach.


# DeliveryDate API

## DeliveryDate API v2 integrated into Timeframe API v4

There will be no API v4 version available for the Delivery Date API v2.

The Delivery Date API v2 functionality from the **Calculate Delivery Date** method has been incorporated into Timeframe API v4. For customers, this means that all delivery-day calculation logic is now handled through the Timeframe API.

Please note that the **Calculate Send Date** method is no longer available in v4.


# Timeframe API

## Combined functionality

The v4 Timeframe API combines functionality that was split across the **Timeframe API** and the **DeliveryDate API** in V=v2. This provides a single, central endpoint for determining which delivery options can be presented to consumers during checkout.

The only exception is the **Calculate Send Date** method from the v2 DeliveryDate API. This functionality is no longer available in v4.

The Timeframe API v4 only supports the **POST** method.

## Two methods

The Timeframe API provides two endpoints, each designed to support a specific functional requirement. Review the use cases for each endpoint and select the option that best meets your needs.


 
 
 Endpoint | 
 Usage | 
 Characteristic | 

 
 
 
 
 singleservice | 
 For a single service | 
 Faster and lightweight | 


 
 multipleservices | 
 For multiple services in one call | 
 Broader overview | 


 


## Address fields: CountryIso and receiverAddress

The CountryCode field used in v2 has been replaced by CountryIso in v4. In addition, the Timeframe API v4 introduces receiverAddress as a dedicated object that contains the address fields CountryIso, city,postalCode, and street. In v2, these address fields were included as separate fields within the request.

The HouseNumber and HouseNrExt fields have been removed from the Timeframe API v4.


 
 
 Timeframe API v2 | 
 Timeframe API v4 | 

 
 
 
 
 Separate address fields | 
 receiverAddress as object for address fields | 


 
 CountryCode | 
 CountryIso | 


 


## From Options to service(s)

In the Timeframe API v2, delivery services were specified through the Options field. In v4, this has been replaced by the service field in the singleservice endpoint and by the services array in the multipleservices endpoint.


 
 
 Timeframe API v2 | 
 Timeframe API v4 / singleservice | 
 Timeframe API v4 / multipleservices | 

 
 
 
 
 Options | 
 service | 
 services | 


 


## Introduction of the field handoverDate

v4 introduces a more clearly defined date field: handoverDate. This field replaces previous variants such as DeliveryDate, OrderDate, and ShippingDate.

The purpose of this date field differs fundamentally from its predecessors: it indicates **the date on which the shipment is actually handed over to PostNL**. The API assumes that the date provided in handoverDate is a valid handover date for the customer. This means that the responsibility for determining the correct date lies with the customer. When setting the date, the following factors should be taken into account:

* Your warehouse planning and operational processes
* Available handover days
* Weekends and public holidays

As a result, the AllowSundaySorting field from v2 is no longer available in v4.

## Difference between numberOfDays and deliveryDays

The way availability is requested differs between the two endpoints. As a result, v4 introduces two fields for requesting a number of delivery days: numberOfDays and deliveryDays.

These fields replace the StartDate and EndDate combination used in API v2. A distinction is made between **the availability of delivery days** for the requested service(s) and the **available delivery days** for the requested service


 
 
 Field | 
 Endpoint | 
 Function | 

 
 
 
 
 numberOfDays | 
 /multipleservices | 
 Defines the number of calendar days, starting from handoverDate, for which delivery day availability is returned. | 


 
 deliveryDays | 
 /singleservice | 
 Defines the number of available delivery days, starting from handoverDate, to be returned in the response. | 


 


## numberOfDays

Use this field to define the number of days for which you want to retrieve the availability of potential delivery days. Starting from the handoverDate, the response indicates whether a delivery service is available for each day within the specified period. For each day, availability is provided per service.

Example: If you set numberOfDays to "7", the response will show the delivery availability for the next 7 calendar days.

## deliveryDays

Use this field to define the number of available delivery days, starting from the handoverDate, that should be returned in the response. Only days on which the requested service is available are returned. Unavailable days are skipped. To determine these available days, the API looks ahead a maximum of 14 calendar days. Note: Unlike numberOfDays, this field requests a specific number of actually available delivery days rather than a continuous date range.

Example: If you set deliveryDays to "7", the response will return up to 7 days on which the requested service is available. The API searches up to 14 calendar days ahead to find those available delivery days.


# Locations API

The Locations API v4 functions in the same way as v2 and includes several enhancements aimed at improving consistency and filtering capabilities. As in v2, v4 provides two endpoints for finding pickup locations: one based on an address (/**near-address**) and one based on geographical coordinates (/**near-coordinates**). A third endpoint is also retained, allowing details of a specific location to be retrieved (/**lookup**).

## Filtering for openingtime

The OpeningTime filter available in v2 is no longer supported in v4.

## Filtering for locationtypes

The locationTypes field in the Locations API v4 allows you to explicitly filter by pickup location type:

* Retail = staffed PostNL retail locations
* Parcel_locker = PostNL parcel lockers

This makes it easy to display only relevant locations to end users and apply business logic that aligns with the requirements of your web shop. For example: specific product categories, parcel dimensions, shipment value, or other shipping conditions may determine which type of pickup location is suitable.

This field is mandatory. At least one value needs to be provided. Please view the OAS for the detailed specification.

## From MaxLocations to numberOfLocations

The MaxLocations field in the Locations API v2 has been renamed to numberOfLocations in v4.

## Changes to address fields

The address fields in v4 use different names than in v2.

In the **/near-address** endpoint of the Locations API v4, the CountryCode field from v2 has been renamed to CountryIso, and HouseNrExt has been renamed to houseNumberAddition. In addition,receiverAddress has been introduced as a dedicated object containing the fields CountryIso, city,postalCode, street,houseNumber, and houseNumberAddition. In the Locations API v2, these address fields were included as separate fields within the request.


 
 
 Locations API v2 (/nearest) | 
 Locations API v4 (/near-address) | 

 
 
 
 
 CountryCode | 
 /CountryIso | 


 
 HouseNrExt | 
 /houseNumberAddition | 


 
 Separate address fields | 
 receiverAddress as object for address fields | 


 


In the **/near-coordinates** endpoint of the Locations API v4, the optional CountryCode field from v2 has been replaced by the mandatory receiverCountryIso field.


 
 
 Locations API v2 (/area) | 
 Locations API v4 (/near-coordinates) | 

 
 
 
 
 CountryCode (optional) | 
 receiverCountryIso (mandatory) | 


 


## Introduction of pickupLocationId

The pickupLocationId field has been introduced in v4 as the primary and standardized identifier for pickup locations.

In the Locations API v2, pickup locations were identified using address information contained in addressType 09. Because address details can change over time, integrations were susceptible to updates and often required maintenance on the customer side.

In the Locations API v4, this approach has been replaced by a single, unique location identifier that remains stable over time. This simplifies integrations and reduces the risk of errors.


 
 
 Locations API v2 (/area) | 
 Locations API v4 (/near-coordinates) | 

 
 
 
 
 The full address and location details must be mapped to the pre-announcement. | 
 Only pickupLocationId needs to be mapped to the pre-announcement | 


 


## pickupDate as mandatory field

The pickupDate field is mandatory in Locations API v4 and replaces the DeliveryDate field used in Locations API v2. This field specifies the date on which the shipment will be delivered to the selected pickup location and made available for collection by the recipient.

The specified date cannot be in the past.


 
 
 Locations API v2 (/area) | 
 Locations API v4 (/near-coordinates) | 

 
 
 
 
 DeliveryDate | 
 pickupDate | 


 


The API uses the date specified in pickupDate as the starting point to determine location availability and opening hours for a number of days ahead.

In the **/near-address** and **/near-coordinates** endpoints, this date is used to determine which pickup locations can be presented to the consumer and which opening hours apply. In the **/lookup** endpoint, pickupDate is used to determine whether the requested location is available and what its corresponding opening hours are.

We recommend setting pickupDate to handoverDate + 1 day. This helps ensure that the pickup options presented to consumers accurately reflect the expected delivery timeline and the availability of pickup locations.

Format: yyyy-MM-dd (for example, "2026-03-10").

## Additional functionality and new fields in the lookup endpoint

The lookup endpoint in Locations API v4 can be used to retrieve the status and details of a specific pickup location. In v2, requests required both a LocationCode and a RetailNetworkID. In v4, these fields have been replaced by a combination of pickupLocationId and CountryIso. In addition, the mandatory pickupDate field has been added to the request, enabling the API to return more up-to-date information about the location.


 
 
 Locations API v2 (/lookup) | 
 Locations API v4 (/near-lookup) | 

 
 
 
 
 DeliveryCode | 
 pickupLocationId | 


 
 RetailNetworkID | 
 CountryIso | 


 
 | 
 pickupDate | 


 



# Return API

## Separation of shipping and return functionality

In API v4, return processes (with the exception of Label-in-the-Box returns) are hosted in a separate Return API. Whereas the functionality for returns in API v2 was part of the Shipment API, return pre-announcements and return labels are created via a dedicated Return API in v4. This technically separates the functionality for return shipments from the functionality for outbound shipments.

## New default return period

In API v2 the default return period is 9 days, starting from the moment the return shipment is pre-notified.

In API v4, the default return period is 35 days, starting from the moment the return shipment is pre-notified.

A return period of 100 days is only permitted if this is included in your contract. If you specify a retunr period of 100 days in the pre-announcement while it is not included in your contract, a warning will be issued and the default of 35 days will be applied.


# Warehouse API

This domain includes the Shipment, Return, Labelling, Confirm and Barcode APIs.

## Introduction of pickupLocationId

In v2, shipments to a retail location or parcel locker required addresstype 09 to be included in the pre-notification. All address fields of the pickup location had to be mapped from Location v2 into the shipment announcement.

In v4, we will introduce pickupLocationId as a single uniform location identifier in the pre-announcement. The use of pickupLocationId is mandatory for shipments to PostNL retail locations or parcel lockers.

You only need to map the pickupLocationId field from Locations v4 to the deliveryLocation segment and include it in the shipment announcement to define the shipment as destined for a retail location or parcel locker.


 
 
 v2 | 
 v4 | 

 
 
 
 
 Pre-announcing with complete pickup point address (addresstype 09) | 
 Pre-announcing with pickupLocationId | 


 
 address mapping required | 
 No address mapping required | 


 
 No unique identifier | 
 Single unique identifier | 


 


## From DeliveryDate to HandoverDate

The meaning of the date fields has changed.


 
 
 v2 | 
 v4 | 

 
 
 
 
 DeliveryDate = expected delivery date determined by PostNL | 
 HandoverDate = expected date on which the shipment is handed over to PostNL | 


 


It is no longer necessary to calculate the expected delivery date yourself and include it in the request. Based on the handoverDate provided in the API request, the Shippingstatus API calculates the expected delivery date and communicates it to consumers through the PostNL consumer app and/or notifications.

When specifying the handoverDate, please take your PostNL cut-off time into account. For example, if you hand over your parcels on January 30 at 22:00, and your cut-off time is 21:00, the correct handoverDate is January 31 for all parcels that are pre-announced between January 30 at 21:00 and January 31 at 21:00.

For some products, providing the handoverDate is mandatory. Please refer to our product documentation for further details.

## AddressLine and address structure

In v4, the StreetHouseNrExt field is replaced by addressLine. This field is intended for situations where an address cannot be split into separate structured fields.

The field combines the street name, house number, and house number addition into a single line. The order of these elements is essential, as PostNL performs parsing on a best-effort basis. Therefore, this field is less reliable than using structured address fields.

For the Netherlands and Belgium, addresses must always be provided using the structured fields:

* street
* houseNumber
* houseNumberAddition
* postalCode

## AddressTypes: from numeric to semantic

In v2, address objects were identified by using numeric addressTypes.
In v4, these have been replaced by clearly named address objects.


 
 
 v2 addresstype | 
 Meaning | 
 v4 address conventions | 

 
 
 
 
 01 | 
 Receiver | 
 receiver | 


 
 02 | 
 Sender | 
 sender | 


 
 03 | 
 Alternative sender | 
 undeliverableReturnAddress | 


 
 04 | 
 Collection address | 
 not yet available in v4 | 


 
 08 | 
 Returnaddress | 
 returnaddress | 


 
 09 | 
 Delivery address (for use with Pick up at PostNL) | 
 deliveryLocation | 


 


This change makes the API more readable and intuitive.
For more information about addressTypes, please refer to the v4 reference documentation.

## Telephone number fields

The SMSNr and TelNR fields have been merged into a single field:


 
 
 v2 | 
 v4 | 

 
 
 
 
 SMSNr + TelNr | 
 mobileNumber | 


 



# Multicollo shipments

Creating a multicollo shipment has been simplified in API v4. In API v2, each parcel had to be pre-announced separately and manually linked using the Groups segment. In API v4, the entire multicollo shipment can be submitted in a single API request.

API v4 automatically creates a separate shipment for each parcel, generates the corresponding barcodes and labels, and links the shipments together. As a result, manual logic for generating and linking multicollo shipments is no longer required.

There are two methods for pre-notifying multicollo shipments:

* **itemCount:** specify the number of parcels that make up the multicollo shipment in the itemCount field. For example, itemCount = 20 results in a multicollo shipment consisting of twenty parcels.
 If a customer reference is provided, the same customer reference will be applied to all parcels within the shipment.
* **items:** this method allows you to provide separate segments for each shipment within the multicollo shipment. Using this method, a unique customer reference can be specified per shipment. Barcodes and labels are also generated automatically and linked together.

A multicollo shipment can consist of a maximum of 50 individual shipments. The product documentation specifies whether multicollo shipping is supported per product and service.

## returnReference

The returnReference field in v4 can only be used for Label-in-the-Box returns that are pre-announced through Shipment API v4 or Labelling with Confirm API v4.

This value is displayed on the invoice and can be used to distinguish the return shipment flow from the outbound shipment flow for invoicing and reporting purposes.


# Labels

## Portrait labels

In the v4 APIs, portrait-oriented labels become the new standard.

This format is better suited to label printers, particularly Zebra printers. It remains possible to generate labels in landscape orientation.

## labelSettings

The Printertype field in v2 is replaced by the labelSettings segment with the fields pageOrientation, outputType, and resolution in v4. These fields provide more control over label generation and allow output to be optimized for specific printer configurations.

* **pageOrientation:** determines the orientation of the label. Supported values:
 * portrait
 * landscape
 The default orientation is **portrait**, which differs from v2 where only **landscape** orientation is available.
* **outputType:** specifies the desired output format. Supported values:
 * zpl
 * pdf
 * gif
 * jpg
 * png
* **resolution:** optional field to specify output resolution. Available for all formats except PDF. Supported values in DPI:
 * 200
 * 300
 * 600
 The default value is 200 DPI.

The table below displays the differences between the v2 and v4 outputType and DPI.


 
 
 Printertype v2 | 
 outputType v4 | 
 resolution v4 | 
 Notes | 

 
 
 
 
 GraphicFile|GIF | 
 gif | 
 200, 300 or 600 DPI | 
 Consolidated into a single GIF output type | 


 
 GraphicFile|PDF | 
 pdf | 
 | 
 PDF is the default output type | 


 
 GraphicFile|JPG | 
 jpg | 
 200,300 of 600 DPI | 
 Optimized for Zebra printers and portrait-oriented labels | 


 
 GraphicFile|ZPL II | 
 zpl | 
 200,300 of 600 DPI | 
 | 


 
 | 
 png | 
 200,300 of 600 DPI | 
 | 


 


## Icons on labels

v4 labels include visual icons that provide immediate insight into important delivery characteristics:

![Icons on labels](/static/images/iconsOnLabels.png)

## Bulk labels

Retrieving multiple labels through regular endpoints is no longer supported. A possible introduction of a dedicated endpoint for this functionality is currently being investigated.


# International shipping

## S10 Barcodes for international shipping

In v4 it becomes mandatory to let the Shipment/Labelling API generate the S10 barcode for international shipments (e.g. CC123456789NL).

## Transition to combi labels for EU shipments

For international shipments within the EU, v4 uses **combilabels** by default. It is no longer possible to explicitly request a single label.

A combined label contains both the PostNL barcode and the barcode of the international network partner, making the shipment immediately suitable for international processing.

Only in exceptional cases where a combilabel cannot be generated, a single label will be returned as a fallback.

For shipments outside the EU, the process remains unchanged.

## Allowing a network partner to select a pickup location

In v4, it is still possible to let the network partner select the pickup location for a pickup shipment. In v2, this is determined based on a product code.

In v4, this can be achieved as follows:

* Omit the deliveryLocation segment and the pickupLocationId field.
* Configure pudo = true in the internationalShipmentData segment.

This indicates that the shipment is intended for pickup, without specifying a particular pickup location. The final pickup location will then be selected by the network partner.
