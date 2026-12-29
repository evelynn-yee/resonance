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
Supply an explicitly authorized local llama profile, matching `LLAMA_ORIGIN`,
agent and sender. Call `observe` only on a verified, pre-screened user turn in
the approved session, with its original text, role, event ID and authorization
and veto decisions. A caller-supplied ID or flag is not proof. Never forward
vetoed material. The caller must handle corrections, pins, scope and source
identity before invoking the experiment. `finish()` drains a bounded, single
worker and returns a local report. Do not import it into cards. No database,
write API, provider fallback or standing subscription. Verify database equality
and ask a fresh chat about a shadow-only fact before shutting down the pilot.

Initial extraction rewrote quotes, failed validation on six of eight examples
and once lost a negation. The revised experiment classifies instead of extracting:
store the full input in the proposed report or abstain. Eight synthetic turns
produced two proposals, three reviews and three skips. No evidence changes or
shadow-only recall. In a separate eight-case check a conditional preference
escaped review, another person's hobby was misclassified (not proposed), and a
plain preference fell below threshold. English cue checks cannot settle scope
or attribution. Shared inference resources can also delay replies. Keep
writeback disabled. Discord ingress was exercised only with SDK fixtures.
