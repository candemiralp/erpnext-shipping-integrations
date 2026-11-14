# Get Status by Reference

Source: /#/http/x-redirect/JTI0ZSUyRlNoaXBwaW5nU3RhdHVzJTJGR2V0U3RhdHVzQnlSZWZlcmVuY2U

Request example:

```
curl -X GET "https://api-sandbox.postnl.nl/shipment/v2/status/reference?detail=true&language=NL&customerCode={{CustomerCode}}&customerNumber={{CustomerNumber}}&reference=REF98173245876329" \
 -H "Accept: application/json" \
 -H "apikey: APIKEY-HERE"
```

```http
GET /shipment/v2/status/reference/{referenceId}
```

# Authentication

This endpoint requires [APIKeyHeader](/llms-pages/http/getting-started-api-v2/how-to-get-started/authorization.md)

# Parameters

| Parameter | Type | Tags | Description |
|  --- | --- | --- | --- |
| `customerCode` | `String` | Query, Required | Customer code as known at PostNL Pakketten |
| `customerNumber` | `String` | Query, Required | Customer number as known at PostNL Pakketten |
| `referenceId` | `String` | Template, Required | The customer reference belonging to the shipment |
| `detail` | `Boolean` | Query, Optional | Option to include old statuses in the response**Default**: `false` |
| `language` | [`Language`](/llms-pages/http/models/enumerations/language.md) | Query, Optional | Language of the returned shipment and status descriptions (default is Dutch). |
| `maxDays` | `String` | Query, Optional | Limit the number of days that will be searched (decrease this amount for better performance). By default this is 90 days in the past. |

# Response Type

**200**: Status object

[`Shippingstatus Response`](/llms-pages/http/models/structures/shippingstatus-response.md)

# Example Usage

```bash
curl -X GET -G \
  --url 'https://api-sandbox.postnl.nl/shipment/v2/status/reference/REF-12345'  \
  -H 'Accept: application/json' \
  -H 'apikey: apikey' \
  -d 'customerCode=DEVC' \
  -d 'customerNumber=11223344' \
  -d 'detail=false' \
  -d 'language=NL' \
  -d 'maxDays=14'
```

# Example Response *(as JSON)*

```json
{
  "CurrentStatus": {
    "Shipment": {
      "MainBarcode": "3SDEVC288882229",
      "Barcode": "3SDEVC288882229",
      "ShipmentAmount": "1",
      "ShipmentCounter": "1",
      "Customer": {
        "CustomerCode": "DEVC",
        "CustomerNumber": "11223344",
        "Name": "Testaccount API PNP"
      },
      "ProductCode": "002285",
      "ProductDescription": "Parcels, domestic &lt;= 10 kg",
      "Reference": "202213331635095807",
      "DeliveryDate": "2022-11-08",
      "Dimension": {
        "Height": "125",
        "Length": "250",
        "Volume": "6250",
        "Weight": "180",
        "Width": "200"
      },
      "Address": [
        {
          "AddressType": "01",
          "Building": "{}",
          "City": "Utrecht",
          "CompanyName": "{}",
          "CountryCode": "NL",
          "DepartmentName": "{}",
          "District": "{}",
          "FirstName": "Peter",
          "Floor": "{}",
          "HouseNumber": "74",
          "HouseNumberSuffix": "{}",
          "LastName": "de Ruiter",
          "Region": "{}",
          "Remark": "{}",
          "Street": "Molengraaffplantsoen",
          "Zipcode": "3571ZZ"
        },
        {
          "AddressType": "02",
          "Building": "{}",
          "City": "Hoofddorp",
          "CompanyName": "PostNL Pakketten",
          "CountryCode": "NL",
          "DepartmentName": "{}",
          "District": "{}",
          "FirstName": "{}",
          "Floor": "{}",
          "HouseNumber": "42",
          "HouseNumberSuffix": "-60",
          "LastName": "{}",
          "Region": "{}",
          "Remark": "{}",
          "Street": "Siriusdreef",
          "Zipcode": "2132WT"
        }
      ],
      "ProductOptions": [
        {
          "OptionCode": "6",
          "CharacteristicCode": "118"
        }
      ],
      "Status": {
        "TimeStamp": "08-11-2022 10:13:20",
        "StatusCode": "7",
        "StatusDescription": "Shipment out for delivery",
        "PhaseCode": "3",
        "PhaseDescription": "Distribution"
      }
    }
  }
}
```

# Errors

| HTTP Status Code | Error Description | Exception Class |
|  --- | --- | --- |
| 400 | Invalid request | [`InternalServerError_ErrorException`](/llms-pages/http/models/exceptions/internal-server-error-error.md) |
| 401 | Invalid apikey | [`Unauthorized_ErrorException`](/llms-pages/http/models/exceptions/unauthorized-error.md) |
| 405 | Method not allowed | [`MethodNotAllowedOnlyGet_ErrorException`](/llms-pages/http/models/exceptions/method-not-allowed-only-get-error.md) |
| 429 | Too many requests | [`TooManyRequests_ErrorException`](/llms-pages/http/models/exceptions/too-many-requests-error.md) |
| 500 | Internal server error | [`InternalServerError_ErrorException`](/llms-pages/http/models/exceptions/internal-server-error-error.md) |

