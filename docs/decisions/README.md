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

The [offline prototype](../../apps/observatory/README.md#person-card-experiment)
uses fixtures in place of an authenticated source. Before any live integration,
require host-supplied identity, audience and purpose checks at assignment and
read time, withdrawal handling, and review for ambiguous identity links.

## 005 · Separate self-description from model interpretation

A Soul Card is the agent's own perspective, not a merge of everyone's
impressions. Keep designed role, observed patterns and aspirations distinct.
An observer can hold a different understanding of another agent or of their
relationship. A statement about someone else cannot directly update that
agent's Soul Card. Owner edits are attributed to the owner, even on Soul.

The [card library](../../apps/observatory/README.md#card-library--unreleased-development-version)
tests this distinction with synthetic records. The operator chooses a speaker,
observer and destination. The model can propose one bounded field or abstain;
it cannot join identities, choose its audience, write a card or invoke tools.
A reviewer sees the prior value, basis and source. Withdrawing a grant hides
its dependent changes rather than silently falling back to a previous belief.
This is not erasure. Before integrating real agents we still need authenticated
stewardship, audience and purpose checks, deletion policy and multi-source review.

## 006 · Separate the observer, the other person and the bond

An agent space owns a database, not a filter over the owner's shared library.
Keep identity metadata local. A person's statement is not evidence of how
an agent feels. Use direct agent reports for that direction's relationship
card. Summarize older and recent evidence separately so one difficult day
does not overwrite the longer bond. Date the experience, not its ingestion.
A period's interpretation is reviewable and retractable, never an input
to another interpretation. The time split and selection limit are hypotheses
to evaluate, not validated measures of relationships.

The owner is trusted across spaces. A temporary reader can see a small
projection for one pair, not search the library. This tests application
boundaries, not isolation from a compromised host, administrator or provider.
