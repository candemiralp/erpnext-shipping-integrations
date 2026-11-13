# Overview errors & warnings

Source: /#/http/x-redirect/cGFnZSUzQWZ1dHVyZS1wcm9vZiUyRnJlZmVyZW5jZSUyNTIwZGF0YSUyNTIwZnV0dXJlLXByb29mJTJGRXJyb3JDb2Rlc0FQSXY0


# Retry mechanism

For errors that require a retry (see the status codes below), we recommend the following retry mechanism.
Do not use the retry mechanism for authorization errors or invalid requests.

* 1 retry directly after the unsuccesful request
* 1 retry per minute for 5 minutes (maximum of 5 retries)
* 1 retry after an hour

If the problem persists, please look for known issues on the availability page.
If the issue persists and no related information is available on our statuspage, please contact us throuhg your usual support channels.


# Statuscode


 
 responses | Description cause(s) | 

 
 
 200+ warning | OK, but check the warning to determine whether additional action is required | 

 400(error) | One or more business errors occurred (please check request on input mistakes) | 

 401(error) | Invalid API key (please check API key) | 

 403(error) | Forbidden | 

 404(error) | Not found | 

 405(error) | Method not allowed | 

 429(error) | Too many requests (please retry) | 

 500(error) | Internal server error (please retry) | 

 503(error) | Service unavailable (please retry) | 

 504(error) | Gateway timeout (please retry) | 

 




# Error

Errors prevent a request from being processed successfully. Direct action is required to resolve the error. Please refer to the tables below for possible solutions.


 
 Error type | Severity | HTTP Status | User-Facing Message | Elaboration on error message | 

 
 
 Invalid request | Error | 400 | An error occurred calling the back-end webservice. | An error occurred calling the back-end webservice. Retry the request or contact support if the issue persists. | 

 OAS Validation Error | Error | 400 | Sender.customerNumber is missing. | The sender customerCode is mandatory and missing. Provide a valid customerCode. | 

 Authorization Error | Error | 400 | The user is not authorized for this operation based on the provided customerCode or customerNumber. | The combination of customerCode/customerNumber is not valid or does not have permission to use this service. customerCode and customerNumber can be obtained via Mijn PostNL Zakelijk. | 

 Business rule violation | Error | 400 | Provided services cannot be combined. Please refer to the product page for valid combinations. | One or more selected services are incompatible. Remove conflicting services and use a supported combination. | 

 Business rule violation | Error | 400 | Receiver.Address must be a business reply number. | The selected service(s) requires the receiver address to be a Business Reply Number. | 

 Business rule violation | Error | 400 | Sender.Address must be a business reply number. | The selected service(s) requires the sender address to be a Business Reply Number. | 

 Business rule violation | Error | 400 | Sender.undeliverableReturnAddress must be a business reply number. | The selected service(s) requires the sender address to be a Business Reply Number. | 

 Business rule violation | Error | 400 | Returnoptions.returnAddress must be a business reply number. | The selected service(s) requires the sender address to be a Business Reply Number. | 

 Business rule violation | Error | 400 | Countries in receiver and sender address are not allowed together for this product. | The selected shipment product does not support this country combination. Choose a compatible product or shipping method. | 

 Business rule violation | Error | 400 | countryIso GG should be used for addresses in Guernsey. | The country code is incorrect for Guernsey. Use countryIso GG. | 

 Business rule violation | Error | 400 | countryIso JE should be used for addresses in Jersey. | The country code is incorrect for Jersey. Use countryIso JE. | 

 Business rule violation | Error | 400 | countryIso IM should be used for addresses in Isle of Man. | The country code is incorrect for Isle of Man. Use countryIso IM. | 

 Business rule violation | Error | 400 | countryIso IC should be used for addresses in Las Palmas. | The country code is incorrect for Las Palmas. Use countryIso IC. | 

 Business rule violation | Error | 400 | countryIso IC should be used for addresses in Santa Cruz. | The country code is incorrect for Santa Cruz. Use countryIso IC. | 

 Business rule violation | Error | 400 | countryIso IC should be used for addresses in Melilla. | The country code is incorrect for Melilla. Use countryIso IC. | 

 Business rule violation | Error | 400 | Evening delivery is not allowed for this shipment. | The evening delivery service is not available for this shipment. Retrieve available delivery services through our Timeframe API. | 

 Business rule violation | Error | 400 | Due to a force majeure, we currently cannot ship to this country. | Shipping to the destination country is (temporarily) restricted. | 

 Business rule violation | Error | 400 | The weight {weight} for shipment {barcode} is not allowed. | The shipment exceeds or does not meet the allowed weight limits. Verify the weight and use a suitable shipment product. | 

 OAS Validation Error | Error | 400 | One or more validation errors occurred. | Check documentation. If unclear, please raise a support ticket. | 

 OAS Validation Error | Error | 400 | customerCode value is required in request body. | The sender customerCode is mandatory and missing. Provide a valid customerCode. | 

 OAS Validation Error | Error | 400 | customerNumber value is required in request body. | The sender customerNumber is mandatory and missing. Provide a valid customerNumber. | 

 OAS Validation Error | Error | 400 | customerCode value and body customerNumber value are required in request body. | The sender customerCode is mandatory and missing. Provide a valid customerCode. | 

 OAS Validation Error | Error | 400 | Receiver.Address is required. | A receiver address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Items.Barcode is required. | The shipment barcode is mandatory for the requested service. Supply a valid barcode or use our Barcode API to generate one. | 

 OAS Validation Error | Error | 400 | Items.Barcode length must be 13 characters. | The supplied barcode length is invalid. Consult our Barcode API documentation for more information. | 

 OAS Validation Error | Error | 400 | Items.Barcode is not a valid 3S barcode. | The supplied barcode does not match the expected PostNL 3S format. Consult our Barcode API documentation for more information. | 

 OAS Validation Error | Error | 400 | Receiver.Address.countryIso is required. | The receiver country code is mandatory for the requested service. Provide a valid ISO-2 country code. | 

 OAS Validation Error | Error | 400 | Items.Barcode Length of 3S type barcode must be between 9 and 18. | The barcode length falls outside the allowed range. Consult our Barcode API documentation for more information. | 

 OAS Validation Error | Error | 400 | Receiver.Address is missing. | A receiver address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Sender.Address is missing. | A sender address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Sender.undeliverableReturnAddress is missing. | A return address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Returnoptions.returnAddress is missing. | A return address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Sender.Address is required. | A sender address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Sender.undeliverableReturnAddress is required. | A return address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Returnoptions.returnAddress is required. | A return address is mandatory for the requested service. Provide the complete receiver address object. | 

 OAS Validation Error | Error | 400 | Sender.Address.countryIso is required. | The sender country code is mandatory for the requested service. Provide a valid ISO-2 country code. | 

 OAS Validation Error | Error | 400 | Sender.undeliverableReturnAddress.countryIso is required. | The return address country code is mandatory for the requested service. Provide a valid ISO-2 country code. | 

 OAS Validation Error | Error | 400 | Returnoptions.returnAddress.countryIso is required. | The return address country code is mandatory for the requested service. Provide a valid ISO-2 country code. | 

 OAS Validation Error | Error | 400 | Receiver.Address.postalCode is invalid or missing. | The receiver postal code is invalid or missing. Verify the address details. | 

 OAS Validation Error | Error | 400 | Address is required. | Address details are mandatory for the requested service. Provide the complete address object. | 

 OAS Validation Error | Error | 400 | Sender and Receiver address are required. | Sender and receiver address details are mandatory for the requested service. Provide the complete address objects. | 

 OAS Validation Error | Error | 400 | Receiver or Sender address requires CountryIso. | The sender and receiver address country codes are mandatory for the requested service. Provide a valid ISO-2 country code. | 

 OAS Validation Error | Error | 400 | CountryIso is required. | The address country code is mandatory for the requested service. Provide a valid ISO-2 country code. | 

 OAS Validation Error | Error | 400 | Barcode is not a valid S10-barcode. | The supplied barcode does not match the expected PostNL S10 format. Create a valid S10 barcode by not supplying a barcode in the request. | 

 OAS Validation Error | Error | 400 | Barcode is required. | The shipment barcode is mandatory for the requested service. Supply a valid barcode or use our Barcode API to generate one. | 

 OAS Validation Error | Error | 400 | Shipment contact information cannot be validated but is required to be validated. | Please supply email and/or mobileNumber in contact segment depending on business rules of the product. | 

 OAS Validation Error | Error | 400 | Email of Receiver is required. | The email address of the receiver is invalid or missing. Verify the contact details. | 

 OAS Validation Error | Error | 400 | Email of Sender is required. | The email address of the sender is invalid or missing. Verify the contact details. | 

 OAS Validation Error | Error | 400 | Phone number of Receiver is required. | The phone number of the receiver is invalid or missing. Verify the contact details. | 

 OAS Validation Error | Error | 400 | Phone number of Sender is required. | The phone number of the sender is invalid or missing. Verify the contact details. | 

 OAS Validation Error | Error | 400 | Email or phone number of receiver is required. | The email address or phone number of the sender is invalid or missing. Verify the contact details. | 

 OAS Validation Error | Error | 400 | Email or phone number of Sender is required. | The email address or phone number of the sender is invalid or missing. Verify the contact details. | 

 OAS Validation Error | Error | 400 | Email does not meet correct format. | The provided email address is invalid or missing. Verify the contact details. | 

 OAS Validation Error | Error | 400 | Receiver needs correct US phone number syntax. | The phone number of the receiver is invalid according to US phone number syntax. Verify the contact details. | 

 OAS Validation Error | Error | 400 | The weight is in wrong format for shipment {barcode}. | The supplied shipment weight does not match the expected format. Expected format is an integer with weight in grams. | 

 OAS Validation Error | Error | 400 | Weight cannot be validated but is required to be validated for this shipment. | The shipment weight is invalid or missing. Provide a valid shipment weight. | 

 OAS Validation Error | Error | 400 | internationalShipmentData.customs segment required. | Customs information is mandatory for this shipment. Include the customs object in the request. | 

 OAS Validation Error | Error | 400 | shipment.items.dimensions.weight is not an integer. | The supplied shipment weight does not match the expected format. Expected format is an integer with weight in grams. | 

 OAS Validation Error | Error | 400 | internationalShipmentData.customs.content is required. | Customs information is mandatory for this shipment. Include the customs object in the request. | 

 OAS Validation Error | Error | 400 | shipment.items.dimensions.weight is required. | The shipment weight is invalid or missing. Provide a valid shipment weight. | 

 OAS Validation Error | Error | 400 | Field customs.content.hsTariffNr must be between 6 and 10. | hsTariffNr must be 6, 8 or 10 digits. | 

 OAS Validation Error | Error | 400 | Field customs.content.hsTariffNr must be between 8 and 10. | hsTariffNr must be 8 or 10 digits. | 

 OAS Validation Error | Error | 400 | Field customs.content.description must be between 1 and 200 long and is required. | Customs content description for the shipment is invalid or missing. Verify the customs details. | 

 OAS Validation Error | Error | 400 | Field customs.content.quantity must be between 1 and 10 long and is required. | Customs content description for the shipment is invalid or missing. Verify the customs details. | 

 OAS Validation Error | Error | 400 | Field customs.content.weight must be between 1 and 10 characters long and is required. | Customs content description for the shipment is invalid or missing. Verify the customs details. | 

 OAS Validation Error | Error | 400 | Field customs.content.value must be between 1 and 8 long and is required. | Customs content description for the shipment is invalid or missing. Verify the customs details. | 

 OAS Validation Error | Error | 400 | Field customs.content.countryOfOrigin must be an existing ISO country code. | Customs content description for the shipment is invalid or missing. Verify the customs details. | 

 OAS Validation Error | Error | 400 | There was a problem processing the JSON value: ...., property is unknown or the value is invalid." | Property is unknown (not known, contains typo or is not camelCase) or property value is not known. | 

 OAS Validation Error | Error | 400 | Total amount of items and given itemCount doesn't match. | itemCount must be same as number of items. Could also be solved by removing itemCount. | 

 OAS Validation Error | Error | 400 | addressLine cannot be combined with street, houseNumber or houseNumberAddition. | Either fill in addressLine or combinaton of street, houseNumber and houseNumberAddition | 

 OAS Validation Error | Error | 400 | something went wrong with reaching pli. | No pickupLocationId was filled in. | 

 OAS Validation Error | Error | 400 | Failed to obtain a label from external service 'CLS'. | Related to international shipments. Possibly has to do with property values being too long for the partner. Also could be related to issues reaching last-mile partner API. | 

 Authentication Error | Error | 401 | Unauthorized | The request could not be authenticated. Verify that a valid API key is provided in the API key header. Also check if the key is provided for the correct environment (sandbox or production). If this error still persists, please reach out to your technical contact. The API keys can be obtained via your account in Mijn PostNL Zakelijk. | 

 Authentication Error | Error | 401 | Failed to resolve API Key variable 'request.header.apikey'. | The required API key header is missing from the request. Add the API key header and resend the request. | 

 Authentication Error | Error | 403 | Forbidden | Authentication succeeded but access is not allowed. Please verify customerCode/customerNumber is authorized for this API. | 

 Business rule violation | Error | 404 | No locations found for payload. | No matching pickup or delivery location was found. Verify the postal code, country, and location parameters. | 

 Business rule violation | Error | 404 | Location does not exist or has been permanently closed. | The supplied pickup location is invalid or no longer active. Retrieve a valid active location ID through our Locations API. | 

 Business rule violation | Error | 404 | This postalCode value cannot be found. | The postal code is not recognized by the validation service. Verify and correct the postal code. | 

 Method Not Allowed | Error | 405 | Only POST requests allowed. | This endpoint only supports POST requests. Adjust the HTTP method and retry. | 

 OAS Validation Error | Error | 415 | Unsupported Media Type. | The API does not support the supplied Content-Type. Use application/json as the request content type. | 

 Too many requests | Error | 429 | Too many requests. Rate limit exceeded. | The allowed API request limit has been exceeded. Reduce request frequency or contact support for more information. | 

 Invalid request | Error | 500 | Unable to apply expression language on the configured URL. | An internal routing or configuration issue occurred. Retry the request or contact support if the issue persists. | 

 Server Error | Error | 500 | Unknown error occurred. | An unexpected error occurred that could not be categorized. Retry the request or contact support if the issue persists. | 

 Server Error | Error | 500 | Internal Server Error. | PostNL encountered an internal processing error. Retry the request or contact support if the issue persists. | 

 Server Error | Error | 500 | Service Unavailable. | The service is temporarily unavailable. Retry the request or contact support if the issue persists. | 

 Server Error | Error | 500 | Gateway Timeout. | The backend service did not respond in time. Retry the request or contact support if the issue persists. | 

 




# Warning

Warnings result in a 200 OK response and do not prevent further processing.
However, action may still be required depending on the type of warning. For example, if an address cannot be recognized, verify that the address details are correct.


 
 responses | Description cause(s) | 

 
 
 200+ warning | OK, but please check the warning to see if additional action is needed | 

 




 
 Warning type | Severity | HTTP Status | User-Facing Message | Elaboration on error message | 

 
 
 Business rule violation | Warning | 200 | The combination of postalCode and houseNumber has not been found for Receiver.Address. | The supplied receiver postal code and house number combination could not be validated. Verify both address fields. | 

 Business rule violation | Warning | 200 | The combination of postalCode and houseNumber has not been found for Sender.Address. | The supplied sender postal code and house number combination could not be validated. Verify both address fields. | 

 Invalid request | Warning | 200 | Receiver.Address is unknown. | The receiver address cannot be validated. Verify the address details. | 

 Invalid request | Warning | 200 | Sender.Address is unknown. | The sender address cannot be validated. Verify the address details. | 

 Invalid request | Warning | 200 | Returnoptions.returnAddress is unknown. | The return address cannot be validated. Verify the address details. | 

 Invalid request | Warning | 200 | Receiver.Address.postalCode and/or houseNumber are incorrect. | The receiver postal code or house number is invalid. Verify the address details. | 

 Invalid request | Warning | 200 | Sender.Address.postalCode and/or houseNumber are incorrect. | The sender postal code or house number is invalid. Verify the address details. | 

 OAS Validation Error | Warning | 200 | Sender.Address.postalCode is invalid or missing. | The sender postal code is invalid or missing. Verify the address details. | 

 OAS Validation Error | Warning | 200 | Sender.undeliverableReturnAddress.postalCode is invalid or missing. | The return address postal code is invalid or missing. Verify the address details. | 

 OAS Validation Error | Warning | 200 | Returnoptions.returnAddress.postalCode is invalid or missing. | The return address postal code is invalid or missing. Verify the address details. | 

 OAS Validation Error | Warning | 200 | Receiver.Address.houseNumber is invalid or missing. | The receiver house number is invalid or missing. Verify the address details. | 

 OAS Validation Error | Warning | 200 | Sender.Address.houseNumber is invalid or missing. | The sender house number is invalid or missing. Verify the address details. | 

 OAS Validation Error | Warning | 200 | Sender.undeliverableReturnAddress.houseNumber is invalid or missing. | The return address house number is invalid or missing. Verify the address details. | 

 OAS Validation Error | Warning | 200 | The combination of postalCode and houseNumber has not been found for Sender.undeliverableReturnAddress. | The supplied return address postal code and house number combination could not be validated. Verify both address fields. | 

 OAS Validation Error | Warning | 200 | Returnoptions.returnAddress.houseNumber is invalid or missing. | The return address house number is invalid or missing. Verify the address details. | 

 OAS Validation Error | Warning | 200 | The combination of postalCode and houseNumber has not been found for Returnoptions.returnAddress. | The supplied return address postal code and house number combination could not be validated. Verify both address fields. | 

 OAS Validation Error | Warning | 200 | Email is longer than 50 characters. | The provided email address is too long. Verify the contact details. | 

 Invalid request | Warning | 200 | Sender.undeliverableReturnAddress is unknown. | The undeliverable return address cannot be validated. Verify the address details. | 

 Invalid request | Warning | 200 | Sender.undeliverableReturnAddress.postalCode and/or houseNumber are incorrect. | The return address postal code or house number is invalid. Verify the address details. | 

 Invalid request | Warning | 200 | Returnoptions.returnAddress.postalCode and/or houseNumber are incorrect. | The return address postal code or house number is invalid. Verify the address details. | 

 Invalid request | Warning | 200 | Returnoptions.returnAddress is unknown. | The return address cannot be validated. Verify the address details. | 

 Invalid request | Warning | 200 | Sender.Address is unknown. | The sender address cannot be validated. Verify the address details. |
