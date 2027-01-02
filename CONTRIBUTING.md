# Working on Resonance

Use a clean checkout on Linux x86-64, Python 3.13 with venv and pip, and
synthetic fixtures only. No external service or GPU is required for the suites.

```sh
scripts/bootstrap observatory distillery
scripts/test observatory distillery
# Optional: several GB of downloads for the CPU trainer
scripts/bootstrap forge
scripts/test forge
```

With all environments installed, `scripts/test` runs the release and beta
checks, then all three app suites. Naming apps runs only those suites. For
bundle changes run `scripts/test distillery forge` to cover both applications
and the real exporter/importer integration. The packaging checks read files
from the Git index, not unstaged edits. Set OBSERVATORY_PYTHON,
DISTILLERY_PYTHON or FORGE_PYTHON to absolute interpreter paths to reuse existing
environments. Use RESONANCE_TEST_TMPDIR to select local temporary storage
(default /tmp). Don't share a Python environment between the three apps.

When started as root, `scripts/test` runs only the Observatory suite as
UID/GID `1000:1000` using `setpriv` (util-linux), just like the pilot smoke
test. That user needs read and traversal access to the checkout, an executable
Python environment and a writable temporary directory. The launcher creates
a private home there and removes it when the suite exits. Keep any custom
`RESONANCE_TEST_TMPDIR` short so the pilot's Unix socket paths fit the Linux
limit. Non-root callers keep their existing identity.

Optional: with Node, playwright-core and its matching Chromium installed, activate
one application's venv, change into that application directory and run
`TMPDIR=/tmp sh tests/browser.sh`. Keep the test ports 18765–18767 free.
The [OpenClaw connector tests](plugins/openclaw-observatory/README.md#offline-tests)
require a separate local SDK and are not part of `scripts/test`.

Before submitting a change:

- Explain the problem using invented examples; include a failing test or reproduction.
- Update [contracts](contracts/README.md) and test both ends of interface changes.
- Keep a hypothesis separate from a measured result. Report what wasn't run.
- Check staged files for private data. Don't commit local exports or secrets.

## Contributions and licensing

Submit only material you have the right to contribute under the
[applicable project terms](LICENSING.md): AGPL-3.0-only for software and
CC BY-SA 4.0 for original research writing, documentation and diagrams.
Identify third-party material and its source and license before review.
Never submit personal memories or private datasets.
