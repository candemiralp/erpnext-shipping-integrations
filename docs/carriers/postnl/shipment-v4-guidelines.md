# Guidelines

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRlNoaXBtZW50VjRHdWlkZWxpbmVzLmh0bWw





 

# Shipping


## Label creation and shipment manifesting API


 Calling this endpoint creates a shipment label and automatically manifests it. The barcode returned in
 the response is the barcode assigned to that shipment. If you only want to manifest, without creating a 
 label, use the Confirm endpoint. If you only want to create a label without manifesting, use the Label 
 endpoint.
 Currently, the supported shipment scope is limited to basic parcels as shipment type. Use it for standard 
 Benelux shipping flows that fit within this base parcel offering. EU shipments, Rest of World shipments, and other 
 non-base product configurations are out of scope and are not yet supported on this endpoint.



## Specified Guidelines

 Barcodes

 Based on the shipment type and destination in the request, the API assigns the correct barcode type to
 the shipment automatically, removing the need to prefetch an S10 barcode before calling this API. 
 Manually providing a 3S barcode is still possible if necessary but to guarantee uniqueness of these 
 barcodes the use of the Barcode v4 API is required.

 

## Sender and receiver contact data


 Populate receiver contact details in receiver.contact, including email, mobileNumber, firstName,
 lastName, and language. These fields enable delivery notifications, support linking 
 to the receiver's PostNL app account, and improve delivery flows that require proactive contact.
 Refer to the product page for the required contact fields per delivery service.

 

## Address fields overview


 A receiver address can be provided in one of two ways: structured fields or a single combined field when
 the address cannot be split upfront.

 Supported approaches

 
 * 
 Structured fields (recommended): street, houseNumber, houseNumberAddition


 * 
 Single-line fallback: addressLine listing street, houseNumber and houseNumberAddition
 in that mandatory order. 


 
 Do not mix both approaches. If structured fields are provided, addressLine must be omitted.
 Supplying both results in a validation error. 

 Street names containing numbers

 Street names with numeric values are more prone to misparsing. Example: Plein 1813 10 A maps to street Plein 1813, 
 house number 10, addition A. Use structured fields to reduce ambiguity.

 Important notice: Address validation is applied to the provided fields. Structured fields 
 typically produce fewer address-related warnings than addressLine, which relies on 
 best-effort parsing.

 

## Handover date


 The handover date (handoverDate) defines the intended calendar day of handover to PostNL. This field
 is optional in most cases. When omitted, the API uses the current calendar date as the handover date. 
 Empty or null values are not supported. 

 For letterbox shipment types, handoverDate is required when label generation occurs on a different day 
 than physical handover because the sorting code variable codingText is derived from the handover date.

 Important:Avoid generating labels too early. Manifest data can expire before physical handover to PostNL.

 

## Multicollo (Benelux only)


 For shipments within the Benelux, you can create a multicollo shipment: multiple parcels under one 
 shipment from one sender to one receiver address. All parcels are linked and each parcel receives its
 own barcode and label. Multicollo is only intended for multiple parcels to that same destination.

 You can create multicollo in one of two ways (choose one):

 
 * 
 Provide items[]: define each parcel explicitly. Each item may include a barcode or let the API
 generate it. The response returns a label and barcode per item.


 * 
 ProvideitemCount: let the API generate that number of parcels and barcodes. The response returns
 a label and barcode per generated item.


 
 Do not combine items[] and itemCount in the same request.

 Parent and child parcels

 When using automated barcode generation, the items are linked automatically. The first item in items[]
 becomes the parent parcel and its barcode becomes the parent barcode. All subsequent items are child parcels, 
 and their barcodes are related to the parent barcode.

 The order of items[] is significant: the first item is treated as the parent parcel, so do not reorder 
 the array (including between retries).

 Limitations

 
 * 
 Multicollo is not supported for shipments outside NL/BE and is not available for returns.


 * 
 Multicollo is only intended for multiple parcels to the same destination and is only applicable to 
 the Parcel shipment type.


 * 
 Adding additional shipments by performing follow-up calls is not yet supported and will be offered 
 via a separate endpoint in the future.


 
 

## Label format output and print settings


 OutputType (outputType) defines the label file format encoded in the Base64 response. Supported formats 
 are zpl, pdf, gif, jpg, and png. Select outputType and resolution based on your warehouse printing setup. 
 See the OutputType parameter section for the full value set.

 The response returns label content as Base64 in items[].labels[].label. Each label also includes 
 items[].labels[].labelType and items[].labels[].outputType for reliable downstream processing.

 Resolution (resolution) defines the output DPI. The default is 200. Supported values are 200, 300 and 600. 
 Select a DPI that matches printer capabilities. See the resolution parameter section for details.

 Printing guidance:

 Avoid sending PDF labels directly to Zebra printers. For direct-to-Zebra printing, prefer zpl or use an 
 image-based format supported by the printing flow, such as gif.

 By default, labels are generated with pageOrientation: portrait to support consistent scan performance 
 in sorting and hand-scanning flows. If operations require it, set pageOrientation: landscape to print
 a landscape label with a picket fence barcode orientation.

 Important:Do not scale or modify label output after generation. Post-processing is strongly discouraged 
 because underlying ZPL can change over time. Changes after generation, including scaling, fall outside 
 PostNL's support and warranty scope.

 

## Operational behavior & handling

 Request size

 The total request payload has a maximum size of 200 KB. Larger requests may be rejected by the 
 platform for performance reasons. The returned status code can vary depending on the gateway or 
 infrastructure configuration.

 Warning handling

 Implement warning handling. Warnings may be returned even when a label is created and the shipment 
 is manifested. Warnings do not block processing, but they can reduce first-time-right delivery. 
 More information can be found here.

 Error handling

 Implement robust error handling and structured logging. Errors indicate that the shipment was not processed 
 correctly and delivery may be at risk. Capture traceId for diagnostics and apply retry logic only where 
 appropriate. A 200 OK confirms technical acceptance, not that all shipment conditions are met.
 More information can be found here.

 HTTP status code behaviour

 For expected responses per endpoint, refer to the HTTP status code table in this documentation. 
 It shows which status codes can occur in which scenarios and the recommended client behaviour, 
 such as retrying for transient or rate-limit responses, correcting and resubmitting for validation 
 or business-rule failures, or escalating with the provided traceId when support is required.
