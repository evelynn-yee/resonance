# Local retrieval and observation pilot · historical results

These observations describe retired experiments on an isolated development
installation, not benchmarks or setup instructions for schema 20. For the
unreleased notebook, see [current setup and verification](../memory-first.md).
The published 0.5.1 pilot does not include this connector.

## Retrieval

Three passes used 21 synthetic questions and four short documents. In the
first pass, lexical lookup found 6/12 targets and hybrid found 12/12, with no
extra facts on either path and nine negative questions. Across 63 lookups per
path the medians were 36.8 vs 48.8 ms, p95 47.7 vs 72.0 ms; the first hybrid
lookup took 138.1 ms. The local service was already loaded. Times covered
reader entry through return, not generation or socket overhead.

These were **development-set** numbers. A flower matched a notebook color at
0.55. Raising the threshold to 0.56 rejected that example. A WebChat sender
header was mistaken for a topic. The experiment excluded that wrapper and the
common verb `prefer` from word matching. A forced 600 ms worker stall returned
a literal hit through the adapter at 203 ms, then 69 ms during cooldown.
Connection refusal returned the hit at 47 ms. The outer deadline was 300 ms;
none of these numbers guarantees performance under load or with another model.

## WebChat procedure

The schema 14 comparison used a disposable Gateway and agent, separate mounts,
explicit account links, WebChat only and the embedded text runtime. The checks
required a fresh session, the exact message in history, one matching lookup
and one recorded turn request, excluding title generation. An absent answer
was inconclusive without independent confirmation of explicit silence. For
the tested Ministral 3 8B Instruct template, a local bridge joined adjacent
user blocks with newlines for inference. This was not native dispatch.

The experiment compared no returned facts, literal results and hybrid results
on identical questions. The model used a correction and abstained after
withdrawal. An arithmetic control received no facts but was answered incorrectly
in all three conditions. Model correctness and successful retrieval are different.

## Observation only

A separate, non-writing trial interpreted the original message before scoring
the source and interpretation together. The scorer saw no retrieved hypotheses
or embeddings. Unclear or contradicted readings required review even on a
high salience score. The trial did not establish reliable attribution, authorize
collection or import any proposals into memory.

### Historical raw-first comparison

Initial extraction rewrote quotes, failed validation on six of eight examples
and once lost a negation. The revised experiment classified instead of extracting:
propose the full input or abstain. Eight synthetic turns produced two proposals,
three reviews and three skips. In a separate eight-case check a conditional
preference escaped review, another person's hobby was misclassified but not
proposed, and a plain preference fell below threshold. English cue checks could
not settle scope or attribution. Shared inference resources could also delay
replies. Discord ingress was exercised only with SDK fixtures.
