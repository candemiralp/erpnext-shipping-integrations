# Overview

Source: /#/http/x-redirect/cGFnZSUzQWVuZHBvaW50cyUyRlNoaXBwaW5nU3RhdHVzT3ZlcnZpZXc

# Summary

* Reason to Call: Receive status information about the shipments.
* Input: Customer number, barcode or reference.
* Output: Status information about the shipment(s).
* Guidelines: Read about the use and functionality of the API before starting the implementation.
* OpenAPI Specification: [api.postnl.nl/shipment/v2/status/barcode?swagger](https://api.postnl.nl/shipment/v2/status/barcode?swagger)

# Versioning

      API
      Release date
      Status
      Release notes
      Schema Changes
      Available as

      1_1
      Oct 1, 2012
      Not supported

      1_2
      Nov 8, 2013
      Not supported

      1_3
      Feb 27, 2014
      Not supported

      1_4
      Aug 14, 2014
      Not supported

      1_5
      Jan 12, 2015
      Not supported

      1_6
      Jun 01, 2017
      Supported
      See below
      Yes
      REST and SOAP

      v2
      Feb 12, 2018
      Supported
      See below
      Yes
      REST

# Release notes

## v1.3

* Changed fields in CurrentStatus response:
  Added Shipments/ProductOptions
* Changed fields in CompleteStatus response:
  Added Shipments/ProductOptions

## v1.6

* The following fields have been added to the interface:
  CurrentStatusResponseShipment/DeliveryDate
  CurrentStatusResponseShipment/Expectation
  CompleteStatusResponseShipment/DeliveryDate
  CompleteStatusResponseShipment/Expectation

## V2

* A new method has ben added to the interface;
  /v2/status/{customernumber}/updatedshipments. This method returns the updated statuses for a particular customer number.
  The following fields have been added to the interface;
  * maxDays
  * language

