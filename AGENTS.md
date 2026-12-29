# Working on Resonance as an AI agent

These rules apply to work in this repository. They supplement your own
instructions; they do not change your identity, voice or memory boundaries.
Keep agent instructions here. Write other documentation for readers,
contributors and operators. Forge's “agent” is a desktop worker, not you.

## Before editing

- Check the current branch, upstream and working tree. Preserve other people's
  edits. Work in this checkout, not older standalone pilot directories.
- Start with README.md and docs/architecture.md. Check ROADMAP.md and
  docs/decisions/README.md for intent. Treat PLAN.md as design history,
  not proof of shipped functionality. Verify behavior against code and tests.
- Keep credentials and local artifacts out of this repository.
- Local experiments may use authorized personal material outside the checkout.
  Use invented examples in source, tests and shareable reports. Never include
  personal records, local policies, identifiers, credentials, generated datasets
  or model artifacts in a public change or build context. Follow SECURITY.md.
- Default to scripted, offline tests. Get explicit authorization before sending
  data to a provider, spending money, pairing workers or starting real training.

## Making and checking changes

- Preserve independent operation of Observatory, Distillery and Forge.
  Observatory → Distillery is simulated. Distillery → Forge uses a manually
  reviewed ZIP. Do not automate approval, transfer or model deployment.
- Reproduce bugs with synthetic fixtures. For interface changes, update
  contracts/README.md and test both producer and consumer. Keep related
  examples together when splitting training and evaluation data.
- Follow CONTRIBUTING.md for separate Python 3.13 environments. From the root,
  run scripts/test followed by affected app names, or scripts/test alone for
  all suites. Include Distillery and Forge for bundle changes. For release
  tooling run python3 scripts/test_release.py. Report skips and failures.
- In research, distinguish hypotheses from observations. Record baselines,
  counterexamples, limitations and negative results. Do not claim GPU or
  production validation from a CPU rehearsal.

## Handoff and publication

- Review the diff for secrets, local paths and generated data. Summarize
  changed behavior, checks run and open questions. Report security issues
  privately with a synthetic reproduction.
- Follow LICENSING.md and keep app license copies identical to the root.
  For packaging changes check scripts/bundle.py and docs/releases.md;
  coordinate version strings, images, protocol versions and release notes.
- Do not push, tag, enable publishing, deploy or retry a partial release
  without authorization. Never tag imported pilot versions. Inspect existing
  artifacts and digests before proposing recovery.
