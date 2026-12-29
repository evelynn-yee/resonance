# Local retrieval and observation pilot

An isolated single-account development experiment. Not an installed listener.
The local service was already loaded. Measure time from reader entry through
return, separately from generation or socket timing. Do not assume the same
threshold for other models. No training, promotion or change to the memory engine.

## Retrieval

`tests/semantic_bench.py` runs three passes over 21 synthetic questions with four
short documents. In the first pass: lexical 6/12, hybrid 12/12, no extra facts
on either path, nine negative questions. Across 63 lookups per path: median
36.8 vs 48.8 ms, p95 47.7 vs 72.0 ms; first hybrid 138.1 ms. These are small
**development-set** numbers. A flower matched a notebook color at the original
0.55 threshold. The revised 0.56 threshold rejects that example. The client
also mistook a WebChat sender header for a conversation topic. Remove that
wrapper for search, and ignore the common preference verb `prefer` for overlap.
A forced 600 ms worker stall still returned a literal hit via the adapter at
203 ms, then 69 ms during cooldown. Connection refusal returned the hit at
47 ms. Actual outer deadline is 300 ms; this is not a guarantee under load.

## WebChat procedure

Use a disposable Gateway and agent, a separate pair of empty schema-14 mounts,
explicit account links, WebChat only and the embedded text runtime. Cold-copy
both stopped mounts and run `observatory.verify` on the copy. Use the SDK
`tests/pilot-turn.js` helper with an authenticated loopback RPC client. Require
a fresh session, the exact user message in history, one matching lookup and
one recorded turn request; separate title generation. Verify the outgoing
facts and the reply. No visible answer is inconclusive unless the local
provider independently confirms explicit silence. For the tested Ministral
3 8B Instruct template a local bridge joined adjacent user blocks with newlines
for inference only. This does not test unmodified native dispatch.

Compare no returned facts, literal results and hybrid on identical questions.
Correct a made-up fact, ask again, withdraw the source and repeat. The model
used the correction and abstained after withdrawal. An arithmetic control
received no facts but was answered incorrectly in all three conditions.
Do not treat model correctness as equivalent to successful retrieval.

## Observation only

`observatory.shadow.Shadow` runs on the trusted caller side, not the link socket.
The default workflow for this adapter is now **interpret, then score both**.
Supply an explicitly authorized interpreter role, local scorer with a prompt
for the joint output, matching `LLAMA_ORIGIN`, and verified agent and sender.
No provider is selected implicitly. For example, with the operator's approved
settings and both destinations enabled:

```python
from observatory import card_models, llama, shadow

profile = llama.Profile(url=local_origin, model=scorer_id, prompt=joint_prompt,
                        output=shadow.JOINT)
role = card_models.Role(provider=interpreter_provider, model=interpreter_id)
pilot = shadow.Shadow(profile, agent, sender, interpreter=role, limit=8)
```

A trusted caller may bind its own `generate(role, prompt, data, schema)` transport
instead of the configured card provider. Verify the requested provider and model;
never forward failures to another service. Only call `observe` for pre-screened,
authorized user turns after checking the original event, speaker, session,
overrides, restrictions and duplicates. Permission must cover both destinations.
No implicit upgrade of saved inbox jobs, direct reports or pre-scored submissions.

1. The interpreter receives only `memory`. It returns a short `interpretation`
   and classifies the original text. This is not card synthesis or approval.
2. The scorer receives exactly `memory` and `interpretation`. No prior lookup,
   embeddings or retrieved hypotheses. Require the ordinary seven ratings,
   three flags and reason plus `fit` (`supported`, `unclear`, `contradicted`).
3. Evaluate the ordinary score independently. Unclear or contradicted readings
   require review even on KEEP. Malformed output or failed inference yields
   review, with no raw-only fallback. A proposal uses the exact source, never
   generated text. KEEP does not accept a hypothesis or bypass card checks.

`finish()` drains a bounded worker and returns a sensitive, in-memory report.
Do not import it into cards. No writeback, reader, embedding client or standing
subscription. Confirm database equality and check a fresh session for leakage.

### Historical raw-first comparison

Initial extraction rewrote quotes, failed validation on six of eight examples
and once lost a negation. The revised experiment classifies instead of extracting:
store the full input in the proposed report or abstain. Eight synthetic turns
produced two proposals, three reviews and three skips. No evidence changes or
shadow-only recall. In a separate eight-case check a conditional preference
escaped review, another person's hobby was misclassified (not proposed), and a
plain preference fell below threshold. English cue checks cannot settle scope
or attribution. Shared inference resources can also delay replies. Keep
writeback disabled. Discord ingress was exercised only with SDK fixtures.
