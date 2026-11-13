### Shipping Integrations

A carrier-neutral shipping app for ERPNext (v15). It creates labels, prints them, tracks
parcels and handles return shipments, starting with PostNL for NL / BE / DE. It emits
events that other apps can subscribe to.

### Boundary

This app depends **only on ERPNext** (`required_apps = ["erpnext"]`). It never imports
from or mentions marketplace or e-commerce apps. Other apps integrate with it only
through the extension hooks below. Carrier-specific code stays in
`shipping/carriers/<code>/`.

It cannot be installed next to `erpnext_shipping`. Both apps write the same Shipment
fields, so installing or migrating fails with a clear message if it is present (see
`docs/decisions.md`, ADR-003).

### Extension hooks

Other apps declare these in their `hooks.py`. This app resolves code to run only from
these hooks, never from strings stored in the database.

| Hook | Purpose | Defined in |
|---|---|---|
| `shipping_carriers` | register carrier adapters | story 02 |
| `shipping_event_handlers` | subscribe to shipping events (outbox) | story 11 |

Both are empty in this app for now. Their exact shape is documented when the stories that
use them land.

### Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch develop
bench --site <site> install-app shipping_integrations
```

ERPNext must already be on the bench.

### How to use / operate

- **Roles.**
  - **Shipping User**: create Shipments, request and print labels, create returns.
  - **Shipping Manager**: everything, including carrier accounts, settings, logs and the outbox.

  Both are created on install and re-created on every `bench migrate` if missing.
  Permissions are added by the stories that add DocTypes.
- **Custom fields** on ERPNext DocTypes use the `si_` prefix. They are defined in
  `shipping_integrations/setup/custom_fields.py` and applied on install and every migrate.
  Don't edit them in the Customize Form; the next migrate overwrites them.
- **Decisions and carrier specs.** `docs/decisions.md` (ADR log) and `docs/carriers/`.

### Development

In the Docker dev environment, run everything through `make` from the environment folder:

```bash
make test                                              # all tests on test.localhost
make test ARGS="--module shipping_integrations.shipping.tests.test_install"
make lint                                              # pre-commit: ruff, ruff-format, frappe semgrep, prettier, eslint
make migrate                                           # dev and test sites
```

On a plain bench, use `bench --site <test-site> run-tests --app shipping_integrations`.
The test site needs `allow_tests` on.

Pre-commit runs ruff (line length 110; rules `E,F,I,UP,B,SIM`), ruff-format and the
Frappe semgrep rules (pinned commit). Enable it in your clone:

```bash
cd apps/shipping_integrations
pre-commit install
```

### CI

- **CI** (`.github/workflows/ci.yml`): builds a Frappe/ERPNext version-15 bench, installs
  this app and runs the tests on every push to `develop` and on pull requests.
- **Linters** (`.github/workflows/linter.yml`): pre-commit, the Frappe semgrep rules and
  pip-audit on pull requests.

### License

mit
