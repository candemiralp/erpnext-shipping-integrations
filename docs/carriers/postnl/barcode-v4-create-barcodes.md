# Create Barcodes

Source: /#/http/x-redirect/JTI0ZSUyRkJhcmNvZGVWNCUyRkNyZWF0ZUJhcmNvZGVz

Generates a 3S barcode for domestic and European flows. Optional fields allow specifying the barcode type, a numeric range, and the number of barcodes to return.

```http
POST /shipment/delivery/v4/barcode
```


# Authentication

This endpoint requires [APIKeyHeader](/llms-pages/http/getting-started-api-v2/how-to-get-started/authorization.md)


# Parameters

| Parameter | Type | Tags | Description |
| --- | --- | --- | --- |
| `body` | [`Create Barcodes Request`](/llms-pages/http/models/structures/create-barcodes-request.md) | Body, Required | The payload providing customer details and specifications on the barcode(s) to generate. |


# Response Type

**200**: OK

[`Create Barcodes Response`](/llms-pages/http/models/structures/create-barcodes-response.md)


# Example Usage

```bash
curl -X POST \
 --url 'https://api-sandbox.postnl.nl/shipment/delivery/v4/barcode' \
 -H 'Accept: application/json' \
 -H 'Content-Type: application/json' \
 -H 'apikey: apikey' \
 --data-raw '{
 "customerNumber": "11223344",
 "customerCode": "DEVC",
 "serieStart": "000000000",
 "serieEnd": "999999999",
 "numberOfBarcodes": 1
}'
```


# Errors

| HTTP Status Code | Error Description | Exception Class |
| --- | --- | --- |
| 400 | One or more business errors occurred | [`BadRequestResponse_ErrorException`](/llms-pages/http/models/exceptions/bad-request-response-error.md) |
| 401 | Invalid apikey | [`Unauthorized_ErrorException`](/llms-pages/http/models/exceptions/unauthorized-error.md) |
| 405 | Method not allowed | [`MethodNotAllowed_ErrorException`](/llms-pages/http/models/exceptions/method-not-allowed-error.md) |
| 429 | Too many requests | [`TooManyRequests_ErrorException`](/llms-pages/http/models/exceptions/too-many-requests-error.md) |
