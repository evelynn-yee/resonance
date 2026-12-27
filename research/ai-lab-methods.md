# Where can a machine remember?

**Context and retrieval.** A system can look up a record and include it in a
prompt. [MemGPT](https://arxiv.org/abs/2310.08560) explores managing information
across memory tiers. It's straightforward to edit the source of a retrieved
fact, but the system can miss the right record or retrieve an obsolete one.
Measure whether it found the right evidence separately from how it answered.

**Architecture.** [Memorizing Transformers](https://arxiv.org/abs/2203.08913)
look up internal representations; [Titans](https://arxiv.org/abs/2501.00663)
explores neural memory updated at test time. These are research alternatives,
not features available by adding another container to this repository.

**Training.** A parameter update can change an answer even when no prior event
is in the prompt. It can also disturb unrelated skills. Work on
[catastrophic forgetting](https://arxiv.org/abs/1612.00796) motivates testing
old capabilities after every update. A separate adapter makes an off/on
comparison practical, but disabling an adapter is not selective unlearning.

Resonance starts with external records and separately evaluated adapters.
Compare both to a short instruction before assuming training is necessary.
