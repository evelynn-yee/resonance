# Testing the memory lifecycle · development only

These exercises use invented observations and disposable notebooks. Never use a
live profile, database or chat. From `apps/observatory` use its own Python 3.13
environment. Run without `-O`; checks must be active. No training or deployment.

## Mechanical checks, no network

```sh
PYTHONPATH=tests .venv/bin/python -B -m unittest test_compaction test_retention test_search
PYTHONPATH=. .venv/bin/python -B tests/recall_scale.py
```

The [paired replay](representatives.md) compares twelve observations with and
without compaction. Another fixture checks that all 36 field requests still
happen after compaction, with identical evidence, including non-cited inputs.
Unknown is not a failure. A malformed citation, failed call or concurrent
withdrawal aborts publication. Reindexing reopens archived observations and
invalidates the score cache, without changing the observations themselves.

The scale sweep needs about a gigabyte of temporary space. It grows one SQLite
notebook to 100,000 synthetic records, bypassing learning but using the actual
linked reader. For each size and each mode, discard two warmups and measure 24
serial reads. `semantic` means hybrid, with a cached 1,024-dimensional vector;
`lexical` disables embeddings. The best cosine hit and four lexical hits are
disjoint. Require the best semantic hit and at least one keyword result on every
hybrid read. A four-slot mixture cannot reproduce both complete top fours.
This is one collision stress case, not an estimate of general recall. The
nearest-rank p95 is the second slowest read. No live embedding, network, host
hooks, contention guarantee or reply generation is included.

## Optional local model exercise

Only with authorization to use a trusted local server. Set `LLAMA_ORIGIN` and
`OBSERVATORY_EMBED_URL` to that **same** local origin, `OBSERVATORY_EMBED_MODEL`
to the installed embedding model, and `ENABLE_OPENAI=no`. If the local service
requires authentication use `LLAMA_KEY` and its exact `LLAMA_KEY_ORIGIN` via the
private environment. Never put a credential in a command argument. Then run:

```sh
PYTHONPATH=. .venv/bin/python -B tests/lifecycle_trial.py --local-model MODEL_ID --choices-only
```

Each invocation starts empty. `--choices-only` submits four invented original
self-reports of the same teaching choice on different topics. It then adds a
fifth, contrary choice and dreams again. Look for an observed pattern, not a
personality claim, then check whether the agent qualifies it. Inspect receipts
for held evidence before attributing an omission to dreaming. No autonomous
selection, personal data or real teaching interaction is being claimed.

Omit that flag for four days of invented questions, executed method choices
and a fifth session of probes. `--reflect` optionally asks for a first-person
note about the choice in that simulation. The action itself is recorded even
without a note. The fixture submits neither generated answers nor retrieved
context as new experiences. A separate unlinked control gets no memory or
write binding. Script completion is not a quality score. Inspect which facts
survived intake, what the reader returned and what the responder actually said.

## Development observation · one local 8B model, not a benchmark

With the stricter checks, three of the four initial readings were current; one
was held. The first Soul revision cited all three for `observed_patterns` and
left the remaining fourteen fields unknown. Its awkward claim about there
being an “exception” without an alternative was not a useful qualification.
The contrary story-based lesson was then accepted. The second dream considered
all four current inputs, but returned unknown for **every** field. It did not
maintain the fabricated dislike observed in an earlier experiment. It also did
not retain a qualified teaching pattern. This is still an open model-quality
problem, not evidence of robust self-understanding. The fixture exercises
explicit action reports, not spontaneous self-observation.
