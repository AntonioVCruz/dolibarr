# Additional Dolibarr regression cases

These three source-derived cases complement the two verified cases in
`../test-cases`. They are authored for desktop Chrome, English and EUR on the
standard Eldy interface. They require the additional setup below. Each has one
verified individual browser pass on 2026-12-08; no reliability streak is claimed.
See also the [three demonstration guides](../guides/README.md).

| Case | Business assertion |
| --- | --- |
| [TC-03](test-cases/TC-03%20Partial%20shipments%20preserve%20the%20remaining%20quantity.yaml) | Order ten physical units, validate a six-unit shipment, reopen the order's shipment form and verify six shipped/four remaining after reload; validate the final four, verify six in other shipments, then reopen the original six-unit shipment. |
| [TC-04](test-cases/TC-04%20Partial%20payment%20preserves%20the%20outstanding%20balance.yaml) | Generate a 100 EUR invoice from an order; record 40 EUR, verify 60 EUR outstanding and Started status after reopening; record 60 EUR and verify Paid, zero outstanding and both payment amounts. |
| [TC-05](test-cases/TC-05%20Order%20to%20invoice%20preserves%20line%20values.yaml) | Convert a validated product order into a draft invoice; verify product, quantity three, unit price 12.50, discount 10%, tax 20%, net 33.75, tax 6.75 and gross 40.50 after reopening. |

These cases target the rendered UI and persistence across business documents.
Native PHPUnit coverage already exercises order/invoice conversion; inspect
`test/phpunit/PropalCommandeFactureWorkflowTest.php`, `CommandeTest.php`,
`ExpeditionTest.php`, `FactureTest.php` and `PaiementTest.php` where present.
This contribution does not claim an uncovered application defect, production
traffic measurements or replacement of native tests.

## Browser results, 2026-12-08

| Case | Verified run |
| --- | --- |
| TC-03 Partial shipments | [Passed](https://app.testrigor.com/test-suites/s9NqmyrhLPysZsYkF/runs/8Jf6h6FF69vLfgvft) |
| TC-04 Partial payment | [Passed](https://app.testrigor.com/test-suites/s9NqmyrhLPysZsYkF/runs/j9b9aGiGtAJgnno9K) |
| TC-05 Order-to-invoice values | [Passed](https://app.testrigor.com/test-suites/s9NqmyrhLPysZsYkF/runs/eNfbmcRRNBPGWTmcH) |

Each result matches the current case and transitive rule files, exactly one
remote case/flow, CLI exit 0, and fresh JUnit with one test and no failures,
errors or skips. Cleanup was verified after every attempt, including failures.
Debugging attempts are retained separately; they are not a reliability streak.
Execution used branch `expanded-browser-dolibarr-20261208` in the linked suite.
The original two-case CI selection remains unchanged.
Postflight comparison confirmed the original saved two cases, one rule and
exported settings were unchanged, with no saved global variables. Whole-test
retries were 0; previous-click retries were 2 and parsing used
`STRICT_WITH_AI_FALLBACK`. These passes do not establish operation without
internal recovery or a reliability streak.

## Disposable environment prerequisites

Use a separate synthetic instance and dedicated suite. The original installer
enables only third parties and sales orders. It does **not** prepare this expanded
profile. Do not run these cases against the original preserved instance without
preparing the profile and its cleanup lifecycle deliberately.

In the new instance, enable Third parties, Products, Services, Sales orders,
Shipments, Customer invoices, Banks/Cash, Stock, Purchase orders, Vendor invoices
and Receptions. The administrator needs create/validate/approve/receive/payment
rights for those modules. Use standard numbering, the standard single-currency
line editor and full action captions (`MAIN_BUTTON_SHOW_FULL_TITLE=1`). Keep
mail and external integrations disabled.

Prepare these non-sensitive fixtures through the standard setup/product/stock
interfaces before taking a clean baseline:

| Runtime value | Fixture requirement |
| --- | --- |
| `e2eUsername`, `e2ePassword` | Disposable administrator credentials, supplied privately as with the original tests. |
| `e2eProductRef` | One unique synthetic physical product, for sale and purchase, with no variants, lots, serial numbers or units conversion. For example `DOLI-E2E-JOURNEY-PRODUCT`. Set its default net sales price to 12.50 EUR and sales tax to 20%; the order rule selects the required rate from that initial 20% control. |
| `e2eProductId` | Positive numeric ID of that same product, taken from its card URL. GUIDE-03 verifies the reference before adding its vendor price. |
| `e2eProductOption` | Visible option text for this product in the sales line's Predefined products/services selector. Copy it from the prepared instance; never guess a record ID or use the first option. |
| `e2eWarehouseOption` | Visible option text for the one open synthetic warehouse. Seed exactly 100 units of the product there. |
| `e2eBankAccountOption` | Visible option text for an open EUR synthetic bank account, with an initial balance of zero; no gateway or real banking connection. |

Enable both Products and Services so the line selector is labelled
`Predefined products/services`. Configure stock decrease on shipment validation,
stock increase on reception validation (`STOCK_CALCULATE_ON_RECEPTION=1`, not
on closing), shipment quantity prefilling, and one-stage purchase approval.
Disable lot tracking, automatic order invoicing and automatic supplier invoice
creation. Set `MAIN_REMOVE_DROPDOWN_CREATE_BUTTONS_ON_ORDER=1` so Create shipment
and Create invoice are exposed directly. Leave `SUPPLIER_ORDER_NO_DIRECT_APPROVE`
disabled so the purchasing guide uses Validate and Approve. Keep the standard
Email order method active. Set `MAIN_NO_INPUT_PRICE_WITH_TAX=1` to hide the unused
tax-inclusive price input; tax calculations remain enabled. French domestic tax
rates 0% and 20% must be available;
generated customers must inherit France, have no tax exemption and no default
discount. Do not enable multicurrency, local taxes or invoice-retention rules.

The cases create unique customers/documents through the UI. The purchasing
guide creates its own vendor role and vendor price; it does not consume another
case's customer, invoice or reception. Only the prepared product, warehouse and
bank account are baseline fixtures. Run every case separately from that baseline.

## Selection and validation

Keep the original two-case CI glob unchanged. Extended regressions and guides
are deliberately outside `test/testrigor/test-cases/*.yaml`, and their rules are
outside the original rule glob. For each selected new file, supply **both**
`test/testrigor/rules/*.txt` and `test/testrigor/extended/rules/*.txt`, including
nested dependencies. With the pinned CLI and private token already prepared:

```bash
node "$DOLI_E2E_CLI" test-suite validate-syntax "$DOLI_E2E_SUITE" \
  --test-cases-path 'test/testrigor/extended/test-cases/*.yaml' \
  --rules-path 'test/testrigor/{rules,extended/rules}/*.txt' \
  --explicit-mutations
```

For guide syntax, substitute `test/testrigor/guides/*.yaml` as the case pattern.
In **validate-syntax**, explicit mutations restrict validation to supplied rules;
this does not replace saved content or launch browsers. Do not copy that flag
blindly into a run command. No settings or variable files are imported here.

Browser execution uses one exact YAML path, its case-specific label and both
rule directories. Use a development branch, a dedicated public/private suite
chosen deliberately, private runtime variables and a unique JUnit report path.
File-bearing runs can persist branch definitions and the target URL; preserve
the original saved scope. Check effective case selection before launch because
inherited rule labels can broaden selection. Do not use a rule name as a run
filter. Require exactly one remote case and flow matching the selected filename,
CLI 0, fresh JUnit with one test/no failures/errors/skips, and verified cleanup.

Once the expanded instance, suite and execution scope are designated, this is
the single-case invocation for TC-03 (all private paths must already exist):

```bash
node "$DOLI_E2E_CLI" test-suite run "$DOLI_E2E_SUITE" \
  --localhost --url "http://127.0.0.1.sslip.io:${DOLI_E2E_PORT:?Choose the prepared instance port}/" \
  --test-cases-path 'test/testrigor/extended/test-cases/TC-03 Partial shipments preserve the remaining quantity.yaml' \
  --rules-path 'test/testrigor/{rules,extended/rules}/*.txt' \
  --labels 'dolibarr-partial-shipment' \
  --branch "${DOLI_E2E_BRANCH:?Choose a development branch}" \
  --commit "$(git rev-parse HEAD)" \
  --variables-path "$DOLI_E2E_VARIABLES" \
  --junit-report-save-path "$DOLI_E2E_REPORT"
```

For another case, replace the exact YAML path and its unique label together.
The remaining regression labels are `dolibarr-partial-payment` and
`dolibarr-invoice-conversion`; guide labels are `dolibarr-guide-sales`,
`dolibarr-guide-collection` and `dolibarr-guide-purchasing`. Never launch all six
against one mutable database when qualifying individual passes: this harness
cannot restore the baseline between cases within that run. An unfiltered root
integration run is a separate check of the complete, fixed eight-case scope.
Those cases use unique records, share the prepared product and have sufficient
initial stock. Its expected combined final inventory is six third parties, four
sales orders, four customer invoices, four payments, three shipments, one
purchase order, one vendor invoice, one reception and one buying-price record,
with stock 90 and bank balance 200. Verify those totals and restore the baseline
after the whole run; this does not establish per-case isolation within that run.

## Data ownership and recovery

Each execution owns its generated `DOLI-E2E-` customer and documents; the vendor
guide also owns its generated SKU/buying-price record. The product, bank balance
and warehouse stock change. Unlike the original draft-only checks, these cases
validate accounting/stock documents and intentionally have **no delete-as-cleanup
rule**. Reversal changes business history and is not baseline restoration.

Before running, establish and verify an isolated snapshot/restore procedure,
or use a fresh disposable installation with the same fixtures for each case.
The current installer has reset/install, not snapshot/restore. Reinstalling an
existing instance alone preserves its records. Reset only the explicitly owned
project with its original private env file and confirmation, as described in the
parent README; recreate fixtures afterwards. Never reset shared data.

After every case, including failures, first verify the remote run is terminal,
retain its generated identities/screenshots/JUnit, then restore the owned
baseline. Verify stock 100, bank balance zero and absence of owned documents,
customers and buying prices before the next case. Stop if cleanup is uncertain.
An authored cleanup plan is not evidence that restoration was executed.

The 2026-12-08 browser session used the isolated Docker project
`dolibarr-e2e-expanded-20261208`, bound to loopback port 18088. Its application
source matched `40600bd4e9503559493d4f372cbe19b702f60e90` (25.0.0-beta), with
testRigor CLI 3.0.0, desktop Chrome, English, EUR and a 1280x1024 viewport.
After each attempt, the owned project and volumes were recreated, the installer
was run, and native Dolibarr module/model methods recreated the fixtures.
Generated document directories were assigned to the web-server account before
execution. Inventory checks verified the clean baseline before continuing.

Line creation uses an explicit AI click to focus the wrapped U.P. (net) input;
saved values and totals are checked through visible inputs and tables. Table
assertions identify the generated product row. TC-03 extracts the numeric
quantity from the saved shipment's other-shipments cell, which also contains an
info icon. These details reflect the tested Eldy interface and prepared profile.

## Authoritative saved-suite execution

The expanded saved scope is eight cases (the original two plus these three
regressions and the three guides) and eight reusable rules. Synchronize and
verify that scope before using the saved-only runner. The runner checks saved
bodies, labels, enabled state, dataset bindings and UUIDs against the checked-out
files before and after execution; it does not upload definitions or settings.
testRigor adds rule-name labels after saved execution. The verifier accepts only
those derived from that case's actual nested rule calls and rejects unrelated
extra labels; authored labels must remain present.

`scripts/expanded-fixtures.php` prepares this profile through native Dolibarr
methods after a fresh installation. Invoke it inside the disposable container
with `setup` and `DOLI_E2E_FIXTURE_URL` set to the exact installed origin (without
trailing slash), then assign `/var/www/documents` to `www-data:www-data`. Its
`status` mode reports the inventory without changing it. The source-built
container mounts the scripts at `/opt/e2e`.

Run `test/testrigor/scripts/run-expanded.py` from the repository using
Python 3.12 or newer, Node 22.15.0 and CLI 3.0.0. Supply `--cli` with the absolute
CLI entrypoint and `--output` with a new evidence directory outside the checkout.
Required environment values are:

- `TESTRIGOR_API_KEY`: private token, supplied only through the environment.
- `TESTRIGOR_SUITE_ID`: dedicated Dolibarr suite.
- `TESTRIGOR_EXPANDED_CASE_UUIDS`: JSON object mapping all eight exact case names
  to their saved UUIDs; source names and saved identities must match.
- `DOLI_E2E_PROJECT`: owned project named `dolibarr-e2e-expanded-…`.
- `DOLI_E2E_CONFIRM_RESET`: that same project name, explicitly confirming resets.
- `DOLI_E2E_PORT`: its loopback-only published web port.
- `DOLI_E2E_ENV_FILE`: original absolute private env file outside the checkout.

The runner requires an installed, fixture-ready baseline. It pins the current
image across resets and executes one saved UUID per cloud run, without supplied
branch, commit, labels, case files or rule files. CLI 3.0.0 assigns these runs
the automatic branch and commit `single-test-execution-<UUID>`; both are verified
explicitly in the remote run and JUnit. These are saved-case executions, not
unfiltered root-suite runs. Manifests bind the checked-out harness,
application tree, Docker image, source hashes, UUIDs and fresh remote run IDs.
Each case requires CLI 0, identity-bound JUnit and exactly one passed remote flow
without reported warning/error steps. A terminal failed case is retained and
cleaned before stopping; an uncertain/active run preserves the deployment for
inspection. Successful completion leaves the owned deployment at the baseline.

The separate manual workflow `.github/workflows/expanded-browser-e2e.yml` builds
the checked-out source, prepares fixtures and uses this same runner on Ubuntu.
Configure repository secret `TESTRIGOR_CI_TOKEN` and variables
`TESTRIGOR_SUITE_ID` and `TESTRIGOR_EXPANDED_CASE_UUIDS`. Missing configuration
reports **NOT EXECUTED**. The workflow uploads redacted JUnit and manifests for
seven days and removes its disposable deployment. It does not synchronize root
definitions. The original two-case workflow is still separate.

For reliability, require three consecutive clean passes of each exact case and
transitive rule version with fixed application/runtime/profile inputs and verified
cleanup. If a shared rule changes, restart the affected cases' counts. Record
whole-test retry and previous-click recovery settings separately. Root suite
synchronization, CI expansion and publication are separate operations.
