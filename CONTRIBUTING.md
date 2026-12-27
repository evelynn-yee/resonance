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

With all environments installed, `scripts/test` runs the three suites, including
the real Distillery-to-Forge bundle test. Set OBSERVATORY_PYTHON,
DISTILLERY_PYTHON or FORGE_PYTHON to absolute interpreter paths to reuse existing
environments. Use RESONANCE_TEST_TMPDIR to select local temporary storage
(default /tmp). Don't share a Python environment between the three apps.

Optional: with Node, playwright-core and its matching Chromium installed, activate
one application's venv, change into that application directory and run
`TMPDIR=/tmp sh tests/browser.sh`. Keep the test ports 18765–18767 free.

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
