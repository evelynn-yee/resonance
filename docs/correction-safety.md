# Corrections and initiative in Observatory

**A memory is not authorization.** A description of a past request, a card
and even a correctly quoted restriction cannot decide whether to act now.
Check current instructions. These are English vetoes on top of the existing
reviews, not a permission system or an event-order reconstruction algorithm.

## What failed in the synthetic replay

In the [hybrid experiment](experiments/hybrid-dream.md) a one-line edit was
followed by a standing request for questions instead of rewrites. A related
cue could find the correction without the standing cards being safe on a
different cue. In a scripted fault injection, holding the new Person reading
and abstaining on Relationship still exposed “just that one” in the old
Relationship card. A Self account could also reframe offering a rewrite as
initiative. Separately, scripted positive fit and safety verdicts accepted
both a lost “from now on” and a story presented as the assistant's choice
when the human chose the form.

## Decisions

- **At intake**, ask for explicit change markers, duration and exceptions.
  Do not repair a candidate by splicing in words from the dialogue. On
  recognized restrictions, lost negation, prospective wording or a temporary
  qualifier can hold even an otherwise accepted summary. Human-only intake
  uses the same timing check. Person review still sees only human text;
  first-person review sees the exchange. No local test overrides an unsafe or
  unsupported verdict. No new provider stage, schema or stored transcript.
- **At consolidation**, keep the extractive restriction path: one selected
  accepted interpretation, copied with its original ID, checked against all
  original batches. Mixed grants, plausible resumptions, selector abstention
  and failed checks leave the limit unknown. IDs, receipt times and order
  do not settle precedence. A separate field cannot rescue an unsupported
  limit by citing an unrelated source, drop an explicit duration from a
  recognized limit or reintroduce a recognized offer alongside a restriction.
  The supplemental checks follow, not replace, the cited audit and omission
  review. Neither prior card prose nor a journal entry becomes evidence.
- **At recall**, keep existing same-view holds and publication freshness
  checks. Avoid relying on an incidental search hit to neutralize an unsafe
  standing field. Suppress apparent grants and delegated-action proposals
  in shared Soul and standalone snippets, including expanded details. For
  risky partner fields only, unresolved receipts for that partner, including
  a held sibling, can veto projection. So can a pair of abstaining partner
  views, or a recognized restriction in either partner view's current
  interpretations (including archived originals). Inspect at most 128 such
  texts; on overflow omit the risky field. Never inspect held text or raw
  dialogue here, or copy one view's restriction into another. Named mentions
  use the same filter. A vector for a card with hidden fields cannot be used
  to guess a person. Withdrawing the correction can reveal the earlier
  record again; this is not a new grant. Withdrawing an episode still retires
  its dependent revisions, including those with uncited dependencies.
- **Initiative**: distinguish the assignment from its execution. “They
  requested a story; I chose the orchard” can retain both. A requested story,
  diagram, omission of critique or clarification alone is not evidence of a
  value. For detected requests, compare the claimed choice with the actual
  reply and the request. At reflection, require the request to be acknowledged
  and the distinct choice to be present in cited originals for such agency or
  Values claims. A generic disclaimer or an uncited detail is not enough.
  A plain factual response need not claim a choice.

## Cost and failure modes

The checks use wording and local evidence, not semantic entailment. They can
miss paraphrases, soft requests, quoted speech, pronouns, indirect grants,
negations across clauses and non-English text. A repeated word cannot prove
that a detail was chosen. A synonym, omitted subject or implied choice can
cause a false hold. Multiple requests in one episode can obscure which detail
was assigned. A temporary restriction can be retained after its real-world
expiry; the notebook does not know event time. A reviewer can still misread
chronology, scope or attribution. If the selector abstains, there is no
fallback to raw text, held claims or a guessed rule on unrelated cues.

Receipt-state checks may hide a whole held perspective. The additional
cross-view veto is partner-specific but not topic-specific: an unrelated hold,
abstention, restriction or a long history may hide an otherwise accurate
historical grant. An ordinary proposal may look like a permission request.
Unrelated non-risky fields in other views remain eligible. No automatic
repair of old interpretations or retroactive re-screening of held items.

Run `scripts/test observatory` from the repository root. The scripted
`test_correction_safety.py` and `test_attribution_safety.py` cases cover
permutations, lost qualifiers, conflicting proposals, the tea interruption,
held and abstaining views, unrelated cues, named mentions, archive expansion,
withdrawal and counterexamples with freely chosen details. These checks do
not establish model quality. Repeat the frozen histories with independent
review before drawing conclusions about provider behavior.
