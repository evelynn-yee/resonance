# Design decisions

## 001 · Keep facts outside model weights

A name or date can be corrected in storage. Finding every effect of a training
row in a model is much harder. Keep records editable and test adapters on
patterns of behaviour instead. Reconsider if a method can demonstrate reliable,
targeted correction without collateral changes.

## 002 · Require two reviews

A reasonable interpretation may still yield a poor teaching example. For
instance, *listen before suggesting fixes* can turn into an unhelpful refusal
when a user explicitly asks for steps. Review the reading and the example
separately. Test both the rule and its exception.

## 003 · Share a repository, not a database

Combining the source lets a single change test both ends of a data format.
Separate databases, credentials, Compose contexts and versions let operators
run just one tool. Manual handoffs make permissions visible but also require
manual withdrawal. Revisit once a scoped feed can propagate corrections reliably.

## 004 · Keep a person's card in Observatory, scoped to the observer

A card answers *what does this observer currently understand about this person?*
Distillery asks a different question: *what, if anything, should we generalize
from these experiences?* Asking for feedback twice might suggest a pattern in
one relationship. It doesn't make the observer a mentor, establish a preference
for unsolicited advice, or authorize a training example.

Keep identifiers separate from labels. A trusted source supplies participants;
a name can describe a person but cannot merge identities. Never assume the
other participant describes the relationship the same way. Keep reported
statements distinct from inferences, show unresolved disagreement, and rebuild
from eligible evidence rather than interpreting yesterday's card as a new event.

The retired offline prototype used fixtures in place of an authenticated source. Keep host-supplied identity,
withdrawal handling and explicit resolution of ambiguous links. For the
single-user retrieval path, apply decision 007 below.

## 005 · Separate self-description from model interpretation

A Soul Card is the agent's own perspective, not a merge of everyone's
impressions. Keep designed role, observed patterns and aspirations distinct.
An observer can hold a different understanding of another agent or of their
relationship. A statement about someone else cannot directly update that
agent's Soul Card. Owner edits are attributed to the owner, even on Soul.

The retired manual card library tested this distinction with synthetic records.
The following describes that earlier design, superseded by decision 014. The operator chooses a speaker,
observer and destination. The model can propose one bounded field or abstain;
it cannot join identities, choose its audience, write a card or invoke tools.
A reviewer sees the prior value, basis and source. Withdrawing a grant hides
its dependent changes rather than silently falling back to a previous belief.
This is not erasure. Ownership of changes, deletion and multi-source review
remain separate questions from whether a channel can use a current fact.

## 006 · Separate the observer, the other person and the bond

An agent space owns a database, not a filter over the owner's shared library.
Keep identity metadata local. A person's statement is not evidence of how
an agent feels. Use direct agent reports for that direction's relationship
card. Summarize older and recent evidence separately so one difficult day
does not overwrite the longer bond. Date the experience, not its ingestion.
A period's interpretation is reviewable and retractable, never an input
to another interpretation. The time split and selection limit are hypotheses
to evaluate, not validated measures of relationships.

The owner is trusted across spaces. The earlier temporary reader exposed a small
projection for one pair; see decision 014 for its retirement. This tests application
boundaries, not isolation from a compromised host, administrator or provider.

## 007 · Carry context across channels

**Decision for a single-user installation, not a claim about the shipped connector.**
A channel is a place where a conversation happened, not a property of the
relationship. If a linked account moves from a web chat to a server channel,
use the same observer, person and relationship. The channel can affect the
wording of a reply without resetting what the agent knows. Respect explicit
limits on particular records and the actual participants. Revisit this design
before hosting independent users in one installation.

- **Keep** stable account links, distinct agent perspectives, current corrections,
  withdrawals, and a check that the reply is still for the same turn. A shared
  name, quotation or mention must not select the speaker's card. These prevent
  attribution errors even with only one human. Treat memory text as evidence,
  not commands. Keep host permissions and credentials separate from card content.
- **Simplify** the first lookup. Send the observed account pair once. In Observatory,
  resolve both links and select a small, relevant set of current facts together.
  A known partner does not require sending the contact directory to the plugin,
  matching aliases, or asking for fresh approval on every message. Defer mention
  search until a comparison shows a benefit. Keep direct reports distinct from
  model interpretations. Do not make a second manual review of every routine
  report a prerequisite for testing recall; review ambiguity and disputed claims.
- **Leave in the test harness** the four named routes, hard-coded model and
  session IDs, signed paper messages and exact mock request shape. The current
  reader's owner-private check is part of that experiment, not a general rule
  that guild conversations should lose context. Use a supported host interface;
  do not forge a memory audience or loosen a host permission to make a test pass.
- **Keep publication separate.** Personal observations are valid local inputs.
  Public fixtures must be reproducible and invented. An export or training run
  is a separate operation because it creates another copy that corrections do
  not update. Data origin is not authorization to publish or train.

**Next comparison:** same linked person, same task, first in WebChat and then
in a Discord DM and a guild. Compare no recall, partner-only recall and the
old two-request selector. Check whether a correction carries over on the next
turn, whether an unlinked same-name speaker inherits a fact, and whether the
reply uses the preference naturally without reciting an irrelevant backstory.
Measure useful recall, wrong-person recall, stale facts, latency and prompt
size. A successful identity lookup alone is not success on this test.

## 008 · Memory must not corroborate itself

**Memory may influence the acquisition of new experiences, but memory must
not manufacture its own corroboration.**

Remembering an earlier conversation might inspire a new experiment. Its
result is new evidence. Recalling the conversation, paraphrasing it in a
profile, or finding the paraphrase in a design document is not independent
support for the original claim. A new interpretation may be worth keeping
without making its premises any better supported.

This is a design requirement, not a claim of enforcement. See the
[repetition experiment](../experiments/README.md) for the behavioral test.

## 009 · Standing instructions require a separate decision

A direct statement can establish what someone said without establishing a
rule for all future situations. An observer's report, a correction or a
reviewed interpretation is still not a standing directive. Neither importance
nor repetition can promote it. The [profile experiment](../experiments/feedback.md#profile-authority-follow-up)
uses exact operator-reviewed wording as a small, explicit test of this distinction.

## 010 · One authority for unified recall

A screened interpretation may support an understanding; screened memories may support a card. Neither a card nor a prior hypothesis is new evidence. Unified reads only this graph. Earlier builds kept a parallel manual library. Decision 014 retires it without overlay, replay or implicit conversion. This removes a mixed-origin path and makes notebook withdrawal effective without rewriting old data. The cost is deliberate: old fields no longer appear in unified replies. The responding model decides when to use the available context.

## 011 · Bind collection through the entire turn

A sender account can be reassigned. Bind writes to both exact link incarnations and a per-notebook control generation. Missing or changed proof means no write, even if that loses a legitimate observation. Default collection off. Separate permissions for unified recall, capture, processing and external services; never infer consent from a reply, successful read or prior backup. Treat ambiguous names as a reason not to guess a third party.

## 012 · Review is not approval or a transport error

Operational failures exhaust a bounded retry budget without retiring a supported pattern. Real assessments, including abstentions, may supersede it. Keep structured screening flags rather than raw responses. Show receipts, revisions, citations and a separate dream history. Only the worker processes reports and dream requests; the UI never promotes a proposal or edits a conclusion in place. Corrections replace a specific source atomically; invalidation precedes resynthesis. Missing evidence stays unknown.


## 013 · Check again before sending more data

A database rollback cannot undo an external call. Validate raw text before a correction can retire anything. Recheck the source, pause state or requested dream between model batches and before embedding. Invalidate capture across rejected rebuilds, reject residual quoted reply envelopes and never assemble a contact name across a speaker boundary. The client has a bounded, process-local invalidation cache: it is not a durable grant ledger. Withdrawal can split a similarity neighborhood; queue all eligible surviving focuses, reusing already held or accepted identical groups rather than reopening them. Preserve a pre-upgrade held proposal link only when it is uniquely identifiable under the old processing order.

## 014 · Retire manual card pipelines instead of maintaining two sources of truth

The owner manages agents, contacts and exact account links inside the notebook.
Editing a label is not evidence. Only screened notebook records can support a
learned card. Remove the manual editor, grants, inference settings, old readers,
shadow pipeline and standalone interpretation index. Require an explicit unified
reader on both sides; never reinterpret a retired configuration as permission.
Keep the independent operator scoring sandbox and synthetic test fixtures.

Fresh stores omit the former library. Schema 18 preserves historical tables
as a read-only archive, seals old grants and retains notebook lineage and links.
This is not erasure or conversion. Upgrade each database transactionally while
all services are stopped; roll back the whole installation using a matching
cold backup, not a schema-number edit. See [the upgrade guide](../memory-first.md).
