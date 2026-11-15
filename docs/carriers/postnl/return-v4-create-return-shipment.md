# Create Return Shipment

Source: /#/http/x-redirect/JTI0ZSUyRlJldHVyblY0JTJGQ3JlYXRlUmV0dXJuU2hpcG1lbnQ

Create a return shipment with the provided details, it will return generated labels

```http
POST /shipment/delivery/v4/return/generate
```

# Authentication

This endpoint requires [APIKeyHeader](/llms-pages/http/getting-started-api-v2/how-to-get-started/authorization.md)

# Parameters

| Parameter | Type | Tags | Description |
|  --- | --- | --- | --- |
| `body` | [`Return Shipment Request`](/llms-pages/http/models/structures/return-shipment-request.md) | Body, Required | The details of the return shipment to create |

# Response Type

**200**: OK

[`Shipment Response`](/llms-pages/http/models/structures/shipment-response.md)

# Example Usage

```bash
curl -X POST \
  --url 'https://api-sandbox.postnl.nl/shipment/delivery/v4/return/generate'  \
  -H 'Accept: application/json' \
  -H 'Content-Type: application/json' \
  -H 'apikey: apikey' \
  --data-raw '{
"receiver": {
"address": {
"city": "s Gravenhage",
"countryIso": "NL",
"houseNumber": "3",
"houseNumberAddition": "bis",
"postalCode": "2521CA",
"street": "Waldorpstraat",
"addressLine": "Waldorpstraat 3 bis",
"companyName": "PostNL",
"departmentName": "Finance department"
},
"customerNumber": "123456",
"customerCode": "DEVC"
},
"sender": {
"address": {
"city": "s Gravenhage",
"countryIso": "NL",
"houseNumber": "3",
"houseNumberAddition": "bis",
"postalCode": "2521CA",
"street": "Waldorpstraat",
"addressLine": "Waldorpstraat 3 bis",
"companyName": "PostNL",
"departmentName": "Finance department"
}
},
"labelSettings": {
"printMethod": "consumer",
"outputType": "pdf",
"pageOrientation": "portrait",
"resolution": "200"
},
"shipmentType": "shipmentType8"
}'
```

# Errors

| HTTP Status Code | Error Description | Exception Class |
|  --- | --- | --- |
| 400 | One or more business errors occurred | [`BadRequestResponse_Error1Exception`](/llms-pages/http/models/exceptions/bad-request-response-error-1.md) |
| 401 | Invalid apikey | [`Unauthorized_ErrorException`](/llms-pages/http/models/exceptions/unauthorized-error.md) |
| 405 | Method not allowed | [`MethodNotAllowed_ErrorException`](/llms-pages/http/models/exceptions/method-not-allowed-error.md) |
| 429 | Too many requests | [`TooManyRequests_ErrorException`](/llms-pages/http/models/exceptions/too-many-requests-error.md) |
