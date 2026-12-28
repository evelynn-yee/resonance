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
