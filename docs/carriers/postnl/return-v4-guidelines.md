# Guidelines

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRlJldHVyblY0R3VpZGVsaW5lcy5odG1s

Return
Return API
This API enables the creation of one-way return shipments within the supported return flows.
The response includes label content for consumer printing or a retail barcode, scannable at a
PostNL retail location where the return label is printed by PostNL staff.
Calling this endpoint immediately manifests the return shipment. The barcode in the response
is the shipment identifier applied to the manifested return.
Barcodes
Based on the shipment type and destination in the request, the API assigns the correct barcode type to
the shipment automatically, removing the need to prefetch an S10 barcode before calling this API.
Manually providing a 3S barcode is still possible, if necessary, but to guarantee uniqueness of these barcodes
the use of the Barcode v4 API is required.

Sender and receiver contact data
In a return flow, the sender is the party returning the shipment, typically a consumer, and the receiver
is the party receiving the returned item, typically a business.
Populate sender and receiver contact details in .contact, including email, mobileNumber, firstName, lastName,
and language.
The contact segment enables transmission of a digital proof of handover to the consumer returning the parcel.
It also supports delivery notifications, linkage to the receiver’s PostNL app account, and improved delivery
flows that require proactive contact. Refer to the product page for the required contact fields per
delivery service.

Address fields overview
A receiver address can be provided in one of two ways: structured fields or a single combined field when the
address cannot be split upfront.
Supported approaches

Structured fields (recommended): street, houseNumber, houseNumberAddition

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

Return options
The returnOptions object defines the operational return configuration applied to the shipment, such as
return period, routing, collection, and optional consolidation.
The following service objects are available:

Domestic facilitates standard returns within NL or BE and configures returnPeriod and optional valuableReturn.

International facilitates cross border returns routed via commercial or postal networks and supports
bulk contracts through consolidationMode*.

CollectionService facilitates pickup of return shipments at the sender's location and specifies the collection
date and number of items. Available in NL and BE only.

Important notice: Only one sub-object within retunrOptions may be specified per request; combining properties
from multiple sub-objects is not supported and results in validation error.
        *currently International returns are not yet available in the Return v4  API.

Label & print settings
PrintMethod printMethod defines which party prints the return label. Supported values are consumerPrint and retailPrint.
Select printMethod based on the contractual return setup and country of return.

consumerPrint returns a printable label designed for consumer printing at home.

retailPrint returns a scannable barcode that enables label printing at a PostNL retail location.

OutputType (outputType) defines the label file format encoded in the Base64 response. Supported formats are
pdf, gif, jpg, and png. See the outputType parameter section for the full value set. It is not possible to
specify a resolution.
The response returns label content as Base64 in items[].labels[].label. Each label also includes
items[].labels[].labelType and items[].labels[].outputType for reliable downstream processing.

Operational behavior & handling
Request size
The total request payload has a maximum size of 200 KB. Larger requests may be rejected by the platform for
performance reasons. The returned status code can vary depending on the gateway or infrastructure configuration.
Warning handling
Implement warning handling. Warnings may be returned even when a label is created and the shipment
is manifested. Warnings do not block processing, but they can reduce first-time-right delivery.
More information can be found here.
Error handling
Implement robust error handling and structured logging. Errors indicate that the shipment was not processed correctly and that delivery
may be at risk. Capture traceId for diagnostics and apply retry logic only where
appropriate. A 200 OK confirms technical acceptance, not that all shipment conditions are met.
More information can be found here.
HTTP status code behaviour
For expected responses per endpoint, refer to the HTTP status code table in this documentation. It shows
which status codes can occur in which scenarios and the recommended client behaviour, such as retrying
for transient or rate-limit responses, correcting and resubmitting for validation or business-rule failures,
or escalating with the provided traceId when support is required.
