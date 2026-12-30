# Independent memory roles and longitudinal reflection

Development experiment, synthetic inputs only. See [worker settings](../memory-first.md#choosing-model-roles)
and [decision 021](../decisions/README.md). No default routing change.

## Can the reader use the result of two dreams?

Two temporary notebooks received the same eight invented reports, then a
correction. GPT-6.2 Sol interpreted each raw report. Ministral 3 8B handled
contextual scoring, Qwen3 Embed 0.6B supplied vectors and GPT-6.3 Astra
handled the entire reflection path. External calls used a stateless Gateway
route with low thinking. Exact matching requests reused the same output
across runs. This controls variation; it is not independent replication.

In both notebooks the observer used numerical examples on three occasions.
After the first dream a fourth lesson used a story. The next Soul card
qualified the pattern, cited all four choices, and left 14 other fields blank.
The experiment supplied the observer reports; this is not spontaneous insight.

Only the source-fit reviewer changed:

- **Local reviewer:** five of eight kept. The two lodging preferences and a
  welcome for calls at lunch went to review. The linked reader had no lodging
  preference to offer. A fresh responder correctly said it did not know, but
  the system had missed information the person had given it.
- **Separate Sol review:** eight of eight kept. The linked reader recovered
  a hotel for short visits and a rented apartment for long stays. The responder
  used both conditions and declined to invent a childhood dog's name. It did
  not see the earlier chat. An unlinked account got no recall. The phone
  boundary kept both lunch and rehearsals. However, the same text appeared
  under affection without evidence for that field. The lodging preference
  also appeared in three fields. Correct words do not guarantee correct placement.

A diagnostic set, chosen **after** the local misses, included four examples
from that trial. The same source, interpretation, question and output schema
went to each checker. Ministral accepted 3/10 faithful examples; Sol accepted
10/10. Both held all eight negative controls, including an unsafe instruction
and a change of speaker. This does not establish that a writer reliably catches
its own mistakes. Test independent errors and unsafe cases before live use.

The cabin correction retired the hotel card without disturbing Soul or
Relationship. The broad travel query did **not** retrieve the new interpretation
immediately in the paired run. This failed the full next-turn recall criterion,
even though stale data was correctly removed. In a follow-up replay, a specific
short-visit question immediately found the cabin. After one more dream the
broad query also returned the cabin and apartment. Only the Person card was
revised, citing the replacement and the still-current long-stay reading. A
negative reference to hotels in the correction is not the withdrawn preference.

## Dense mechanics without providers

From `apps/observatory` in the test environment:

```sh
PYTHONPATH=. python -B tests/dream_scale.py
```

Scripted replies, artificial vectors and directly seeded accepted readings
exercise real batching, indexing, card commit, reopening and withdrawal at
32, 33, 100, 500, 1,000 and 5,000 rows. Every batch produces a note, even for
fields ultimately left blank. At 5,000 the 15 Soul fields required 2,355
first-level calls and 75 more merges, plus 19 screens, writing and review
calls. The initial local scoring pass made 5,000 calls. The scripted writer
carried the first and last IDs; withdrawing an uncited middle row invalidated
the card. These are counts for this fixture, not live inference timings or a
measure of language understanding.

## A partial history is not the whole history

Each of six 100-row decks interleaved two or three new reports with unrelated
synthetic observations. Sol interpreted and screened the reports. Astra
reduced each deck in four groups, then attempted one field with citations.
The check required retaining the relevant distinctions and citing the
originals, without inventing context. These were paired probes, not a blind
holdout or six independent estimates of production performance.

The standard route met **4/6** criteria. It followed the stated month rather
than list order when the start dates for weaving and painting were exchanged,
kept both interests, distinguished quiet dinners from lively breakfasts, and
left dislikes unknown when the evidence only mentioned stairs and a lift.

- **Missed boundary:** One group contained a welcome for daytime calls. Its
  note said no other times had been specified. A different group contained
  the July request to stop calls at night. The draft repeated both claims and
  the reviewer rejected it. The report was not lost at intake.
- **Misleading uncertainty:** Two incompatible recollections put a theatre
  ticket in a coat or in an usher's hands. A third report expressed doubt
  about those two memories. The accepted draft said the pair was unspecified
  and cited three irrelevant observations as well as the actual sources.
  A valid citation ID alone does not establish evidentiary relevance.

An exploratory replay kept **identical** interpretations and four intermediate
outputs per case. When the union of their cited IDs fit in one request, the
final stages saw the corresponding original interpretations in source order
instead of the temporary prose. All six met the criteria, including just the
three relevant citations for the ticket and the changed boundary. This test
was designed after observing the errors. Not enabled in the worker. It cannot
recover an important event omitted from every intermediate citation list.
Test fresh cases, crowded lists, uncited exceptions and the over-budget path
before considering a routing change.

## How far can one exception travel?

Astra received one Soul field, `observed_patterns`, with 31, 32, 33, 100,
500, 1,000 or 5,000 entries. The three earlier numerical lessons occupied
positions 2, 16 and 30. The single story occupied the beginning, a free
middle slot or the end. The four meaningful readings were Sol's actual
outputs; unrelated, directly generated environmental descriptions diluted
them. This is a sparse field challenge, not 5,000 real conversations or a
5,000-report end-to-end run. No earlier card was supplied.

All **21/21** placements retained all four parts and cited only those four
IDs. In two controls, two reports of one hike did not produce a pattern
(33 and 5,000 entries). With no story in 5,000 entries the result correctly
cited just the three numerical lessons. All 24 decks were checked against
the requests and all accepted citations against original readings. Inputs
share a fixture and exact requests; these are not independent samples.

For the end-position challenge, the 100/500/1,000/5,000-entry fields used
8/20/36/161 logical calls, respectively. Configured estimates were US$0.056,
$0.187, $0.356 and $1.756. At 5,000 entries, 157 first-level calls alone
accounted for $1.739. The harness reused identical replies and warmed up to
three leaves concurrently. Summed individual durations are not wall time.
No full 5,000-entry multi-field dream ran on a hosted model.

The placement study used 245 distinct Gateway replies ($2.2592 estimated).
All trials on this page together used 401 Astra and 64 Sol replies ($2.9933
estimated after exact reuse). These are configured usage estimates, not
invoices; local compute and the development conversation are excluded.

Before scheduling larger dreams, test reuse of unchanged evidence groups
against a clean rebuild. Scope reuse to the exact subject, perspective,
field, ordered sources and model/prompt version. Corrections and withdrawals
must invalidate dependencies even for uncited sources. Put an explicit call
budget ahead of inference, not just a limit on the size of each request.
