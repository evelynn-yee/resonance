# Observatory · engineering questions

Start with the [running pilot](README.md). This plan describes how to test its limits.

1. **Durability.** Interrupt a synthetic inference, restart the container and compare job IDs, profile revisions and outcomes. Rehearse a cold restore on separate paths before trusting upgrades.
2. **Calibration.** Benchmark an actual local model on unseen examples, separate from preset responses. Track malformed answers, missed contradictions, incorrect recurrence, false dismissals and the human review burden independently. Keep the model, prompt revision and decoding parameters fixed across repeats.
3. **Consent.** A saved record is not a training grant. Design a purpose-scoped read interface and test expiry, replay, corrections and withdrawals against the [fixture contract](../../contracts/README.md) before connecting Distillery.
4. **Retrieval.** Compare retrieval to a no-memory baseline on synthetic questions. Check whether corrected facts supersede earlier records rather than merely adding another competing answer.

A connector, automatic ingestion, model training and private retention are outside this pilot.
