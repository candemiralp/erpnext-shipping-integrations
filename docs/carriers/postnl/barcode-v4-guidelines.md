# Guidelines

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRkJhcmNvZGVWNEd1aWRlbGluZXMuaHRtbA





 

# Barcode

 Barcode generation API

 The Barcode API v4 generates one or more unique shipping barcodes for use with the Delivery v4 
 shipment flows, including the Label and Shipment endpoint, and for follow-up manifesting via Confirm.

 Using this API is optional. Delivery v4 endpoints can assign shipment identifiers automatically 
 based on customer code, shipment type, and destination.

 In advanced integration scenarios, barcode generation can be constrained to a specific subrange 
 by providing serieStart and serieEnd for a customerCode. This option is intended for controlled 
 allocation and is not required for standard shipping flows.

 In Delivery v4, barcode type selection is derived from shipment data. This removes the need to 
 select barcode series based on product code, as required in earlier versions.

 Barcodes generated via this API are unique and reserved at creation time. A successful 200 OK
 response returns one or more barcodes that can be used immediately.

 Use generated barcodes as part of an active shipping flow and avoid generating them in advance or 
 maintain a long-term barcode inventory. Barcode range management and uniqueness are handled by PostNL.

 Barcodes have no lifecycle beyond creation. They cannot be retrieved, updated, cancelled, 
 or extended after generation.

 

## Operational behaviour & handling


 Request size

 The total request payload has a maximum size of 200 KB. Larger requests may be rejected by the platform for 
 performance reasons. The returned status code can vary depending on the gateway or infrastructure configuration.

 Warning handling

 Implement warning handling. Warnings may be returned even when a label is created and the shipment 
 is manifested. Warnings do not block processing, but they can reduce first-time-right delivery. 
 More information can be found here.

 Error handling

 Implement robust error handling and structured logging. Errors indicate that the shipment was not processed correctly, 
 which may put delivery at risk. Capture traceId for diagnostics and apply retry logic only where 
 appropriate. A 200 OK confirms technical acceptance, not that all shipment conditions are met.
 More information can be found here.

 HTTP status code behaviour

 For expected responses per endpoint, refer to the HTTP status code table in this documentation. It shows 
 which status codes can occur in which scenarios and the recommended client behaviour, such as retrying 
 for transient or rate-limit responses, correcting and resubmitting for validation or business-rule failures, 
 or escalating with the provided traceId when support is required.
