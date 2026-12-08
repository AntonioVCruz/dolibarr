# Dolibarr demonstration journeys

These three independent testRigor guides demonstrate broader business workflows
and reusable rules. They deliberately overlap the focused regression cases.
Each has one verified individual browser pass on 2026-12-08 against the prepared
25.0.0-beta profile. These links record individual browser passes; authoritative
suite and hosted verification are recorded separately in the PR. No reliability
streak is claimed for the guides.

| Guide | User journey and observable outcome |
| --- | --- |
| [GUIDE-01 Sales fulfillment and billing](GUIDE-01%20Sales%20order%20through%20shipment%20and%20customer%20invoice.yaml) | Create a unique customer and ten-unit product order, validate shipment of all ten, create/validate its invoice and reopen the order and shipment. Verify product/customer identity, shipped quantity and 125 EUR due. Payment is outside this guide. |
| [GUIDE-02 Invoice collection](GUIDE-02%20Customer%20invoice%20through%20partial%20and%20final%20payment.yaml) | Create a unique customer and a standalone 100 EUR service invoice, record 40 then 60 EUR, verify the persisted remainder, Started/Paid status transitions and payment rows. No order or another guide's invoice is required. Bank reconciliation is outside this guide. |
| [GUIDE-03 Purchasing and receiving](GUIDE-03%20Purchase%20order%20through%20receiving%20and%20vendor%20invoice.yaml) | Create a unique third party, enable its vendor role and add its product buying price; create/approve/place an order, validate receipt of ten units and create/validate a 125 EUR vendor invoice. Vendor payment is outside this guide. |

The sales and purchasing guides use fixture-backed physical products; the
collection guide adds its service line through the UI. Business documents and
payments under test are created through the interface, not precomputed by API.
The fixture product ID identifies setup data, not a CSS/XPath locator. Assertions
use visible form labels, table columns, generated identities and saved URLs.

The business-impact rationale is qualitative. No production usage statistics
were available, and these examples do not establish gaps in native coverage or
maintainer preference for testRigor. Existing PHPUnit object tests and HTTP Hurl
workflows remain complementary.

Follow the [extended prerequisites, execution selection and recovery procedure](../extended/README.md).
Both original and extended rule directories are required. Each guide starts with
its own login and data ownership, in a fresh browser, from the clean synthetic
database/stock/bank baseline. They must run serially as separate cloud runs with
external baseline recovery between cases. Labels alone do not isolate saved
suite content. In particular GUIDE-02 never consumes GUIDE-01's invoice.

## Browser results, 2026-12-08

| Guide | Verified run |
| --- | --- |
| GUIDE-01 Sales fulfillment and billing | [Passed](https://app.testrigor.com/test-suites/s9NqmyrhLPysZsYkF/runs/coifE96guegzfLTYv) |
| GUIDE-02 Invoice collection | [Passed](https://app.testrigor.com/test-suites/s9NqmyrhLPysZsYkF/runs/ot5dvMXBMCrQLecpR) |
| GUIDE-03 Purchasing and receiving | [Passed](https://app.testrigor.com/test-suites/s9NqmyrhLPysZsYkF/runs/f9tARDhYGtjpeDm3P) |

Each linked result matches the current guide and transitive rule files, exactly
one remote case/flow, CLI exit 0, and fresh JUnit with one test and no failures,
errors or skips. The isolated database, document storage and fixtures were
recreated and verified after every attempt. The sales guide left stock 90; the
collection guide left bank balance 100; purchasing left stock 110. Each reset
restored stock 100, bank zero and no generated business documents or buying
prices. Failed debugging attempts are retained separately.

The purchasing guide uses an explicit AI click on the vendor-reference pencil
icon and checks the saved reference after reopening. Its saved receipt includes
a Comment column, so received quantity is the fifth column. All business
assertions use the visible saved records and values. See the
[execution profile and recovery details](../extended/README.md) for prerequisites
and the tested application revision. These are individual passes; reliability
qualification and CI expansion remain separate work.
