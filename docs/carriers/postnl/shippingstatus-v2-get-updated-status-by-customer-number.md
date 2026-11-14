# Get Updated Status by Customer Number

Source: /#/http/x-redirect/JTI0ZSUyRlNoaXBwaW5nU3RhdHVzJTJGR2V0VXBkYXRlZFN0YXR1c0J5Q3VzdG9tZXJOdW1iZXI

Request example:

```
curl -X GET "https://api-sandbox.postnl.nl/shipment/v2/status/11223344/updatedshipments?period=2022-12-25T10:00:00&amp;period=2022-12-25T10:12:00" \
 -H "Accept: application/json" \
 -H "apikey: APIKEY-HERE" \
```

```http
GET /shipment/v2/status/{customernumber}/updatedshipments
```

# Authentication

This endpoint requires [APIKeyHeader](/llms-pages/http/getting-started-api-v2/how-to-get-started/authorization.md)

# Parameters

| Parameter | Type | Tags | Description |
|  --- | --- | --- | --- |
| `customernumber` | `String` | Template, Required | Your customer number |
| `period` | `array` | Query, Optional | Optional array which defines a specific period in which to return updated shipments. For optimal results, schedule calls at a frequency between 5-15 minutes and align the requested period accordingly to ensure complete coverage of past updates. Shorter periods yield improved response times. The API accommodates a maximum requested period of 2 hours, granting access to shipment data up to 48 hours in the past. Please use the following format: YYYY-MM-DDTHH:MM:SS and repeat this variable to define the period (e.g. /updatedshipments?period=2022-11-07T12:00:00.000&period=2022-11-07T12:05:00.000).**Constraints**: *Maximum Items*: `2` |

# Response Type

**200**: Updated statuses

[`array`](/llms-pages/http/models/structures/shippingstatus-response-updated-shipment.md)

# Example Usage

```bash
curl -X GET -G \
  --url 'https://api-sandbox.postnl.nl/shipment/v2/status/11223344/updatedshipments'  \
  -H 'Accept: application/json' \
  -H 'apikey: apikey' \
  -d 'period[0]=2022-11-07T12%3A00%3A00.000' \
  -d 'period[1]=2022-11-07T12%3A05%3A00.000'
```

# Example Response *(as JSON)*

```json
[
  {
    "Barcode": "3SDEVC2260332157",
    "CreationDate": "2022-11-07T00:00:00",
    "CustomerNumber": "11223344",
    "CustomerCode": "DEVC",
    "Status": {
      "Timestamp": "2022-11-08T02:17:49",
      "StatusCode": "5",
      "StatusDescription": "Zending gesorteerd",
      "PhaseCode": "2",
      "PhaseDescription": "Sortering"
    }
  },
  {
    "Barcode": "3SDEVC775533088",
    "CreationDate": "2022-11-07T00:00:00",
    "CustomerNumber": "11223344",
    "CustomerCode": "DEVC",
    "Status": {
      "Timestamp": "2022-11-08T04:15:00",
      "StatusCode": "13",
      "StatusDescription": "Voorgemeld: nog niet aangenomen",
      "PhaseCode": "1",
      "PhaseDescription": "Collectie"
    }
  },
  {
    "Barcode": "3SDEVC563372025",
    "CreationDate": "2022-11-07T00:00:00",
    "CustomerNumber": "11223344",
    "CustomerCode": "DEVC",
    "Status": {
      "Timestamp": "2022-11-08T04:15:00",
      "StatusCode": "13",
      "StatusDescription": "Voorgemeld: nog niet aangenomen",
      "PhaseCode": "1",
      "PhaseDescription": "Collectie"
    }
  },
  {
    "Barcode": "3SDEVC336510881",
    "CreationDate": "2022-11-08T00:00:00",
    "CustomerNumber": "11223344",
    "CustomerCode": "DEVC",
    "Status": {
      "Timestamp": "2022-11-08T01:01:28",
      "StatusCode": "1",
      "StatusDescription": "Zending voorgemeld",
      "PhaseCode": "1",
      "PhaseDescription": "Collectie"
    }
  }
]
```

# Errors

| HTTP Status Code | Error Description | Exception Class |
|  --- | --- | --- |
| 400 | Invalid request | [`InternalServerError_ErrorException`](/llms-pages/http/models/exceptions/internal-server-error-error.md) |
| 401 | Invalid apikey | [`Unauthorized_ErrorException`](/llms-pages/http/models/exceptions/unauthorized-error.md) |
| 405 | Method not allowed | [`MethodNotAllowedOnlyGet_ErrorException`](/llms-pages/http/models/exceptions/method-not-allowed-only-get-error.md) |
| 429 | Too many requests | [`TooManyRequests_ErrorException`](/llms-pages/http/models/exceptions/too-many-requests-error.md) |
| 500 | Internal server error | [`InternalServerError_ErrorException`](/llms-pages/http/models/exceptions/internal-server-error-error.md) |

