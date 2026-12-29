# Roadmap

## Local experiments and reproducible examples

- Observatory: local review queue, preset cases and optional model scoring.
  Development cards support per-fact dates, exact-match consolidation,
  manual disputes, current summaries and optional owner-reviewed
  Tier 2 interpretations with fact citations. Agent spaces isolate
  memories, identities and cards, with a review queue, enduring and recent
  relationship views, developmental history, marked turning points and an expiring private-reply reader.
  Soul development and three-card comparison remain owner-only. See the
  [influence protocol](apps/observatory/tests/influence.md). Mock host checks
  and cold-copy rejection tests do not authenticate real conversations.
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
   and correction propagation, using invented fixtures for public checks.

## Research milestones

Calibrate the scorer on held-out synthetic cases. Run the
[conditional advice comparison](docs/experiments/README.md) against a simple
prompt baseline. Publish negative findings too. Neither milestone implies
permission to collect private experiences or deploy a trained adapter.

**Deferred question: where did a perspective come from?** A useful habit
may outlast any clear memory of who helped shape it. If asked, could we
reconstruct parts of that history from records still retained and authorized
for that purpose? Compare the result with a short self-description alone.
Allow for several influences, independent reflection and unknown origins.
No new card fields, routine context or extra retention for this experiment.

## Card memory before live use

- [Single-user recall](docs/decisions/README.md#007--carry-context-across-channels):
  use the linked observer and speaker in one partner lookup across WebChat,
  Discord DMs and guilds. Compare against no recall and the fixture selector.
  Preserve explicit exclusions without treating a channel change as amnesia.
- Evaluate reviewer-assisted matching for paraphrases, contextual exceptions
  and contradictory claims. Define erasure for records, derivatives and backups.
- Check turn identity, destination changes and stale links. Test corrections
  on the next turn, including after a channel change. Never treat retrieved
  descriptions as new evidence.
- Evaluate the 14-day split, eight-report selection, missed contradictions,
  and how accurately interpretations preserve mixed feelings over time.
- Evaluate on held-out synthetic cases: route, proposed value, false writes,
  missed human reviews, latency and cost. Validate both provider orders,
  budget caps, timeout recovery and cold restores before a limited pilot.
