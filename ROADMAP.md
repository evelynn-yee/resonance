# Roadmap

## Working with synthetic data

- Observatory: local review queue, preset cases and optional model scoring.
- Distillery: interpretation, counterexample review and manual dataset export.
- Forge: controller/worker CPU rehearsal, bundle import and separate GGUF recovery.
- The upstream change feed is simulated. There is no automatic pipeline.

## Before a first Resonance release

1. Review the public scope, citations, license and contribution terms.
2. Rehearse cold restores on copies and test all four image builds. Verify Unraid
   storage, network isolation, worker pairing and the actual ROCm hardware.
3. Connect a private Gitea test repository. Exercise rejected tags, registry
   permissions, image pulls and rollback. Decide how to package desktop files.
4. Test a purpose-scoped Observatory connector, including revocation, expiry
   and correction propagation, without personal data.

## Research milestones

Calibrate the scorer on held-out synthetic cases. Run the
[conditional advice comparison](docs/experiments/README.md) against a simple
prompt baseline. Publish negative findings too. Neither milestone implies
permission to collect private experiences or deploy a trained adapter.
