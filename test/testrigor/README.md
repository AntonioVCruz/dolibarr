# Browser E2E checks

Three additional [regression cases](extended/README.md) and three
[demonstration guides](guides/README.md) each have one verified individual browser
pass on 2026-12-08. They require extra modules and synthetic fixtures and remain
outside the existing two-case CI globs. Their linked READMEs record the runs,
tested profile and cleanup. Authoritative and hosted verification are recorded
separately in the PR; no reliability streak is claimed for the expanded cases.

These optional testRigor checks exercise customer and sales-order editing in the
browser. The harness builds the checked-out Dolibarr PHP source with pinned
PHP 8.2 Apache and MariaDB 11.4 base images.

TC-01 creates a unique customer, renames it, reopens its card from the customer
list to verify persistence, deletes it, and checks absence from that list.
Both cases require runtime values `e2eUsername` and `e2ePassword`; keep these
out of committed variable files.

TC-02 is a draft sales order journey: create a unique customer and draft order,
add a service at 12.50 EUR with quantity 2 and zero sales tax, change quantity to
3, reopen from the order list, and verify the saved amount, quantity and price.
It deletes the order before deleting its customer. The shared rule logs in and
creates each case's own customer; cases must start in separate fresh sessions.
Existing PHPUnit tests already cover proposal/order/invoice object conversion;
the browser case adds rendered form, rich-text entry, navigation and saved-input
checks. Run sequentially; each case starts with its own generated customer and
cleans up through the interface.

Existing `test/hurl/gui` checks exercise HTTP-level GUI responses, and
`test/hurl/api/thirdparties` and `test/hurl/api/commande` cover API workflows.
`test/selenium/test_thirdparty.xml` also covers third-party browser interactions.
These two cases add the specific rename and order-line persistence journeys
through rendered forms; they complement existing coverage and require a
testRigor account and dedicated suite.

Before list assertions, each case opens a list URL filtered by its unique customer
name or order reference. Deletion checks reopen that same filtered list and require
the explicit "No record found" result. These checks also work when an empty list
hides its column labels. Pagination and default sorting do not hide matching rows.
The shared rule derives the application's origin from its authenticated URL;
this disposable harness serves Dolibarr at the web root. Generated names contain
only letters, digits and hyphens, and draft references contain only letters,
digits and parentheses, so these filters need no additional query escaping.

## Local setup

Requirements: Docker Compose v2 with `up --wait`, Docker BuildKit, bash, OpenSSL,
curl and Git. The installer requires BuildKit and rejects `DOCKER_BUILDKIT=0`
before creating credentials or calling Docker. For direct Compose builds, keep
`DOCKER_BUILDKIT=1`; legacy builders do not honor the per-Dockerfile exclusions.
On Windows use Git Bash or WSL with access to the Docker daemon and a forward-slash
absolute path to the private env file.

Choose a private path outside this checkout whose parent directory already exists:

```bash
export DOLI_E2E_ENV_FILE=/absolute/private/path/dolibarr-e2e.env
bash test/testrigor/scripts/install-dolibarr.sh
```

The installer generates three random passwords once. Keep the env file private.
The local administrator is `e2e_admin`; its password is the
`DOLI_E2E_ADMIN_PASSWORD` entry. The service listens only on `127.0.0.1:18082`.
Its configured base URL is `http://127.0.0.1.sslip.io:18082/`. This existing DNS
service resolves the hostname to loopback; verify that resolution on your host.
It creates no public application listener or DNS record. Use this disposable
synthetic-data environment only; the URL serves HTTP.
No database port is published. The database uses an internal network; the web
container also has a bridge network for the loopback port. Mail is disabled.
Use synthetic data only. Existing host Dolibarr configuration and custom
modules are excluded from the image build by `Dockerfile.dockerignore` when
using the required BuildKit builder.

The test profile uses Dolibarr's `MAIN_BUTTON_SHOW_FULL_TITLE=1` preference so
order actions have visible labels. Provisioning keeps installer parameters and
post-install configuration together in `scripts/provision.sh`.

Repeat `install` to verify an existing installation without replacing credentials
or database contents. Use `status`, `logs` and `restart` for local operations.
For a separate instance, set a unique `DOLI_E2E_PROJECT` starting with
`dolibarr-e2e-`, a free `DOLI_E2E_PORT`, and a separate private env file. Existing
configurations retain their installed base URL; use a fresh project when changing
that URL. The `reset` command requires `DOLI_E2E_CONFIRM_RESET` to equal the chosen
project name (default `dolibarr-e2e-local`) and deletes
this harness's named database, configuration and document volumes, preserving the
external env file and checkout. Then run `install` again. Keep any diagnostics
outside version control; installer logs remain inside the document volume and
may contain sensitive configuration details.

UI cleanup runs only after the preceding assertions succeed. A failed case can
leave synthetic customers or orders in the persistent local volumes; running
`install` again preserves those records. After inspecting diagnostics and checking
that the remote run has stopped, recover a disposable instance with the same
project name and private env file used to install it:

```bash
export DOLI_E2E_CONFIRM_RESET="${DOLI_E2E_PROJECT:-dolibarr-e2e-local}"
bash test/testrigor/scripts/install-dolibarr.sh reset
bash test/testrigor/scripts/install-dolibarr.sh install
unset DOLI_E2E_CONFIRM_RESET
```

Reset deletes that project's database, configuration and document volumes, so
collect needed diagnostics first. Alternatively install a fresh project with its
own free port and private env file, and retain the failed instance for inspection.

Record the application commit, dirty source changes, harness file hashes, built
image ID and base digests separately. A successful installer or HTTP probe does
not establish browser rendering or a passing E2E test. Rebuild when source changes;
this environment does not mount a live editable source tree.

## Browser execution

Use a dedicated testRigor desktop Chrome suite in English with one node and
automatic retries/retests disabled. Each case needs a fresh browser session.
The pinned client is `@testrigor/testrigor-cli` 3.0.0. Its supported Node range
is `^22.12.0 || >=24.0.0`; Node 22.0-22.11 and 23.x are unsupported.
`package.json` and `package-lock.json` pin its dependency graph and integrity
hashes. Copy both into a private tooling directory and run
`npm ci --engine-strict --ignore-scripts --no-audit --no-fund` there. Installation scripts stay
disabled; the native CLI entry point and local parser work without them.
Review lockfile changes before updating the CLI. The case-binding code uses
the pinned CLI's internal parser and must be checked again on every upgrade.
Keep the project token in a private file and read it into the child process's
`TESTRIGOR_API_KEY`; no saved CLI authentication or default suite is required.
Runtime variables are `e2eUsername` (`e2e_admin`) and `e2ePassword` (the generated
`DOLI_E2E_ADMIN_PASSWORD`). Supply their JSON file outside the checkout, then
remove that temporary file after execution. Run history may retain synthetic
inputs; choose suite visibility deliberately.

With `DOLI_E2E_CLI` pointing to that package's `bin/run`, use a named development
branch and a unique report path outside the checkout:

```bash
: "${TESTRIGOR_API_KEY:?Read the designated private token for this invocation}"
node "$DOLI_E2E_CLI" test-suite run "$DOLI_E2E_SUITE" \
  --localhost --url "http://127.0.0.1.sslip.io:${DOLI_E2E_PORT:-18082}/" \
  --test-cases-path 'test/testrigor/test-cases/*.yaml' \
  --rules-path 'test/testrigor/rules/*.txt' \
  --labels 'dolibarr-customer-smoke,dolibarr-order-persistence,create unique Dolibarr customer' \
  --branch "${DOLI_E2E_BRANCH:?Choose a named development branch}" \
  --commit "$(git rev-parse HEAD)" \
  --variables-path "$DOLI_E2E_VARIABLES" \
  --junit-report-save-path "$DOLI_E2E_REPORT"
```

This development invocation omits `--explicit-mutations`. Authoritative saved
suite replacement is a separate operation. For validation, supply both cases
and their rule to strict syntax validation before executing. Require CLI exit 0,
fresh matching JUnit with two tests and zero failures/errors/skips, and the exact
two passed remote cases with one flow each. Inspect warnings/replays and cleanup;
CLI exit 0 alone is insufficient, including for rejected startup URLs.

## Optional GitHub Actions workflow

Run the maintained configuration and JUnit gate regression fixtures offline with
Python 3 and bash; no Docker, credentials, network or testRigor runs are needed:

```bash
bash test/testrigor/scripts/install-dolibarr.sh check-gates
```

If Windows exposes Python 3 as `python`, prefix the command with `PYTHON=python`.

This command extracts only the six validator function definitions from the actual
workflow. Its positive JUnit and status fixtures preserve the native-CLI and REST
response structures with synthetic suite, case, branch, commit and task identities.
Negative reports mutate that structure. Fixtures are not evidence of a live run;
the numeric run state comes from the HTTP status, while JSON status is text.
A missing named branch (HTTP 404) is allowed only after the root status is idle. It checks valid inputs and rejects malformed configuration, missing or
nonzero CLI exits, missing/malformed reports, failed/skipped/extra/missing/duplicate
cases and mismatched suite, task, branch or commit identities. It also exercises
application ref policy, task-URL parsing and terminal/busy status checks. An optional second
argument selects a workflow copy for checking intentional gate mutations.

`.github/workflows/e2e-tests.yml` runs only by manual dispatch. It is advisory
until maintainers choose to make it required.
The configuration job reads no checkout and exposes only a readiness boolean;
missing configuration skips the E2E job and writes **NOT EXECUTED** to the job
summary. This successful skip is not a passing browser test. Ref policy runs
before any checkout or secret access; credential-free gate fixtures run before
the configuration job, and the E2E job requires all three jobs to succeed.

Before enabling it, choose a suite owner and token holder, reserve a dedicated CI
suite, and import the two cases and rule through an approved root synchronization.
Configure the suite as described above; its required non-secret execution profile
is versioned in the workflow. Disable automatic whole-test retries/retests in the UI.
The manifest's `required_suite_profile_unverified` field records requirements,
not observed settings. The workflow does not read or replace suite settings or
saved cases/rules. The owner must confirm actual settings separately before
execution; a manifest or passing run does not prove settings were checked.

Configure repository secret `TESTRIGOR_CI_TOKEN` and variables
`TESTRIGOR_SUITE_ID` and `TESTRIGOR_CASE_UUIDS`. The latter maps the two stable
case names to their saved UUIDs, obtained from the suite UI or a private export:

```json
{
  "TC-01 Customer rename persists and deleted customer leaves the list": "<saved case UUID>",
  "TC-02 Sales order line quantity persists after reopening": "<saved case UUID>"
}
```

The workflow supplies these identities in temporary copies of the case files and
selects those UUIDs explicitly. The repository cases stay portable between suites.
The CI token is mapped to `TESTRIGOR_API_KEY` only in the credential gate,
browser run and redacted diagnostics steps. CI uses REST status and JUnit, so a
suite CI token is sufficient; it does not require MCP access.

An empty `upstream_app_ref` builds the dispatched repository revision.
A value such as `develop` or `24.0.4` builds that ref from `Dolibarr/dolibarr`
with this harness overlaid, and records both source and harness revisions.
Only `develop`, numeric release tags (`major.minor` or `major.minor.patch`),
and approved lowercase full commit SHAs are accepted. Branch and tag names are
expanded to canonical refs. PR refs and arbitrary SHAs are unsupported.
A trusted owner must approve each audited commit SHA in the optional
space-separated repository variable `TESTRIGOR_TRUSTED_APP_SHAS`; the workflow
contains no built-in approved SHA.
Review application source before approving a SHA. Dispatch only trusted harness
revisions and application code: provisioning executes the selected source,
and rendered content is exercised through an authenticated testRigor run.
The job limit is 35 minutes. Logs and JUnit artifacts have unique run/attempt
names and seven-day retention. Flow warnings remain in the linked service run;
inspect them before claiming a reliability streak.
The manifest includes the resolved `npm ls --all --json` dependency tree and
hashes of the package manifest and lockfile.

Concurrency serializes this repository's jobs by suite ID without cancelling an
active job. It is not a global suite lock; coordinate manual and other-repository
runs with the owner. GitHub may supersede a pending job. The CLI can cancel an
existing conflicting run, so do not share an active CI suite with development.
After a timeout or cancellation, check service activity before retrying.

The person enabling the workflow owns failure triage and credential rotation.
Rotate by replacing the CI secret; removing it or the suite variable makes the
gate skip execution. The workflow can be removed independently of the case files.

## Maintenance and limitations

Record validation results, exact input identities and run links with the proposed
change or in its review evidence. Re-run affected checks after changing cases,
fixtures, dependencies or the workflow; an earlier result does not verify new inputs.
Browser coverage is limited to these English administrator journeys. Syntax,
installation and skipped workflows do not establish a browser pass, reliability,
release compatibility or synchronization of authoritative saved suite bodies.

Base images are digest-pinned, but packages installed with apt are not individually
pinned. Generated administrator and database passwords remain in the disposable
web container environment until it is removed. The loopback hostname depends on
the public sslip.io resolver; CI checks its resolution before starting a cloud run.

Upstream submission requires agreement on the external service and dependencies,
suite ownership, credential custody, vendor links and maintenance. The lockfile
and package manifest and the narrow `.gitignore` exception expand this contribution to thirteen files. Agree on a
permitted PR classification or packaging with maintainers before submission;
do not bypass the contribution file-count policy. Recheck the target branch's
current policies and checks after any base alignment.
