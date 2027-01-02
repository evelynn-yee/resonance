# Design decisions

This log preserves the reasoning at the time of each decision, including
experiments and superseded designs. For current behavior, start with the
[architecture](../architecture.md) and [contracts](../../contracts/README.md).

## How to read earlier decisions

- **Cards and evidence:** 014 retired the parallel manual pipeline. Decisions
  017, 023 and 037 describe schemas 20, 21 and 22. Owner adjustments (042)
  affect presentation, not the learned record.
- **Dreaming and recall:** 028–030 cover hybrid dreams, budgeting and journal
  recovery. Decisions 038, 040 and 041 refine projection and freshness.
- **Operations:** 031 covers offline upgrades. Decision 036 replaces the split
  deployment in 034. Read 039 together with 043 for per-role models and the
  separately authorized live cue route.
- **Training handoff:** 044 adds exporter checks. Forge still validates every
  imported ZIP independently.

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

**Proposed comparison at the time:** same linked person, same task, first in WebChat and then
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
[repetition experiment](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Research-journal) for the behavioral test.

## 009 · Standing instructions require a separate decision

A direct statement can establish what someone said without establishing a
rule for all future situations. An observer's report, a correction or a
reviewed interpretation is still not a standing directive. Neither importance
nor repetition can promote it. The [profile experiment](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-feedback#profile-authority-follow-up)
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
cold backup, not a schema-number edit. See [the upgrade guide](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first).

## 015 · Preserve evidence while changing its retrieval cost

Screening a single observation cannot predict every future pattern. Make weak
retention optional, not a new default or an automatic reward for self-origin.
Keep numerical evidence and profile identity apart from free-text explanations.
A compacted group is one derived understanding with direct citation edges, not
an extra witness. Hide covered originals only from ordinary retrieval and
synthesis. Never store an irreversible paraphrase in place of an observation.
A group and its cited cards commit together after a final version check. This
can abort a busy dream, but prevents publishing a stale summary over a correction.
Missing scores stay unknown. See [controls and trade-offs](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#experimental-lifecycle).

## 016 · Separate search budgets from permission lifetimes

Meaning and exact words surface different evidence. Limit candidates per
subject and perspective, then rerank with the original vectors. Never treat an
index match as authorization. Reserve time for post-read identity and permission
checks. On an optional lookup deadline prefer intact standing cards to an empty
request. On failed authorization or transport drop everything. A longer read
budget does not justify a longer-lived response, write grant or transcript cache.

## 017 · Separate what happened from what we think now (schema 20)

This supersedes 015 and the previous migration plan. A weak signal can only
become interesting in retrospect. Ingestion still checks authority, attribution,
fit and safety; it does not ask a single experience to prove its significance.
Use one receipt for the raw event, one immutable reading, one creation time
and a mutable integer salience. `memory_content` exposes exactly those four
values; the event key and the record ID join the operational tables. A score
of 50 before the first dream means uncalibrated, not a model judgement. An
absent relevance cache distinguishes that case from a considered 50.

No synthesis jobs or persistent understanding objects. Card revisions share the
indexed object table for transactional invalidation and vector maintenance,
but are outputs, never observation inputs. Scope, authorization, fault state,
embeddings and links are not additional autobiographical facts. Correct by
superseding an event, not editing the past. Withdrawal redacts the raw source
and retires dependent outputs; it is not a forensic purge of the database.
Old schemas are intentionally unsupported: refuse them rather than guess how
to recover experiences that earlier versions discarded. Start with fresh paths.

## 018 · Dream on the whole eligible history, then reduce search cost

Each direction has its own evidence set. Current archived interpretations still
count; review, withdrawn, foreign and derived records never vote. Look for up
to six semantic neighbours per observation. Reassess changed neighbourhoods
and refresh all scores every 30 successful dreams. Similarity is a candidate
selector, not evidence of importance or proof of equivalence. Exact through
384 readings in a scope, then bounded sign-projection windows and exact cosine
reranking. Approximation can miss a relevant neighbour; unlike scoring, the
field pass never prunes history by this ranking. The score and redundancy
judgement are distinct: a recurring theme can be important even though many
examples are interchangeable. The search archive is not a disk-space quota.

Ask each field separately even if the input set has not changed. A paragraph
may express a new conclusion, but it must cite eligible observations. Unknown
is an explicit outcome. Treat malformed outputs as failures, not unknowns.
The model never reads a previous card to establish a new one. Identical output
need not create a duplicate revision. Commit scores, revisions, links and
compaction atomically after inference; a concurrent edit invalidates the plan.
This prioritizes consistency over throughput on a continuously busy notebook.

## 019 · The absence of a conclusion is information

One repeated choice is not evidence about every aspect of the observer.
Ask a concrete question for each field, check sufficiency before writing, then
check a proposed paragraph against its cited originals. On insufficient or
unsupported evidence, leave the field unknown. On invalid output, abort the
cycle. Do not confuse these cases. A novel numeric token is a conservative
reason for review at intake or abstention at reflection; a model previously
invented a worked example that even passed its own fit check. See [field
experiments](../experiments/reflection-prompts.md). These checks cost additional
inference and do not certify a psychological conclusion.

## 020 · A qualified observation is not an unsupported claim

A recurring action can coexist with exceptions. Different interests can
both persist. Even incompatible recollections can support an account of
uncertainty. Ask the narrow field question first, write the account before
choosing its sources, then check support and omissions separately. Count
occasions rather than receipts when checking a repeated behaviour. Keep
record timestamps out of reflection, without altering the original memory.
The [paired trials](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-reflection-prompts#follow-up-a-pattern-can-have-exceptions)
show higher coverage, more calls and remaining unsupported acceptances;
retain abstention and strict structural checks.

## 021 · Keep interpretation, reflection and salience separately routable

A good paragraph can be suppressed by a reviewer that mistakes two conflicting
recollections for an unsupported description of uncertainty. Give the explicit
reflection role the field's entire decision, not just the paragraph. Keep
intake source checks independently configurable: using the intake model for a
second call avoids an extra recipient but may share that model's blind spots.
Retain existing defaults, local contextual scoring, explicit external routes,
source-level correction and atomic dreams. Never relax a hold to improve
coverage. See [worker roles](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#choosing-model-roles).

## 022 · Reuse exact first-pass requests, not conclusions

A scheduled dream can be dominated by answering the same question about the
same unchanged source groups. Opt in per worker, never via notebook content.
Keep one bounded generation in RAM; matching includes the whole group, not
just cited witnesses. A null is reusable, a failed request is not. Always
run later stages afresh when applicable. Never use a previous card as evidence.
Publishing a generation depends on the same successful commit as the cards.

This trades restart savings for simpler deletion, isolation and recovery.
A stale summary can still omit an important exception. Force periodic full
reflection and explicit cold checks, require a per-dream call ceiling, and
block automatic retries on failure. Do not combine this with an untested
change to how the writer reads evidence. See [worker policy](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#incremental-dreaming)
and the [initial comparison](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-incremental-dreaming).

## 023 · Capture an exchange, interpret an episode (schema 21)

Default to human-only capture. Require independent owner, plugin and writer
consent to retain a final assistant reply. One session can contain many tasks;
use a bounded window and allow related turns to reconnect around a detour,
without multiplying witnesses through overlapping membership. Interpret
Person, observable self behaviour and interaction independently. A method is
not an emotion. The original restrictions on prose and fields were superseded by 024.
Keep shared lineage even across abstentions: losing a single source retires
all views of the episode. See [protocol](../../contracts/README.md#capture),
[operator controls](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#conversation-episodes) and
[synthetic evidence](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-episodes).

## 024 · Separate evidence checks from fixed categories

A controlled action menu discarded meaningful context before the dream writer
could evaluate it. Use free prose for each perspective and consider all its
fields. Preserve the observer's expressed feelings without treating suggestions,
reenactments or repetition as independent support. Run the standard field tests,
cited and omitted evidence reviews and distinct-occasion check, not a second
episode-only templating system. Keep consent, scope, withdrawal dependencies and
owner-only projection unchanged. There is no runtime option to disable evidence
review for the comparison. See [operator notes](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#conversation-episodes).

## 025 · Allow a new interpretation without inventing past testimony

Amend 024: first-person interpretation can develop at dream time. Keep factual
intake and distinguish a direct account from a new, labeled reflection on the
same sources. Remove sentiment-specific intake instructions, the quote test and
the prior evidence screen for interpretive fields. Review the draft for field
fit, proportionality, alternatives, attribution and counterevidence. Distinct
occasions inform that judgment rather than vetoing every single-event draft.
Keep factual review for Person, limits and past records; do not infer someone
else's experience. A reflection cannot bootstrap its own evidence by returning
as an extra reading. See [what a dream can add](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#what-a-dream-can-add).

## 026 · Write before naming; never infer permission from a missing correction

[The revised trial](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-episode-reflection) filled Admiration in
12 of 13 snapshots. To test how much came from asking, give each first-person
perspective one open pass, not one prompt per possible trait. No taxonomy
enters the writer or reduction. File each finished passage at most once, with
an explicit unfiled option. Attach original citations and apply the source
and exception reviews from 025. Keep factual prompts separate. The old
single-field method remains for controlled tests, not as a fallback after
abstention. Fewer nonempty fields alone cannot establish quality.

That trial also lost an editing limit in one view. Distinguish task boundaries
from attempts to manipulate retention. Withhold unresolved episode views in
linked recall, not just their held text. Use extractive, vetoable selection for
recognized changed limits, not generated exceptions. See [operator limits and
recovery](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#corrections-and-held-episode-readings).

## 027 · Preserve verified discoveries before naming themes

[Open discovery](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-open-discovery) lost grounded connections
when a taxonomy could not accommodate them. Add an opt-in alternative to 026:

1. Draft without a field list, quota, previous card or journal. Person is
   third-person and factual; Soul and Relationship may interpret in first person.
2. Check passages against their cited readings, then check uncited originals
   for exceptions. Preserve grounded passages even when they are not traits.
3. Carry the private journal in the same immutable owner revision and withdrawal
   graph. Do not embed it, search it, project it or treat it as evidence. This
   avoids an independent retention path. It copies history across revisions;
   losing one dependency retires the whole revision. Reconsider independent
   journal storage before high-volume use. Failed publication preserves the
   previous revision, not a partial journal.
4. Ask five stable questions per perspective in a separate call. Null is valid.
   Verify populated answers separately. Descriptive closeness, not a social
   score; no invented reciprocity. Use screened wording for recognized changes
   in permission. Keep grant-like notes out of theme selection.
5. The interpreter groups old and new eligible entries with dynamic titles.
   The reflector chooses up to 15 distinct representatives without a minimum.
   Prefer significant changes, independent recurrence and useful differences,
   not repeated wording, seniority or slot occupancy. Validate the title plus
   verbatim entry against original readings. Retain questions as questions.
   No fabricated composite; category labels and positions can change. Batch
   grouping and rolling selection trade global ranking for bounded requests.
6. Use fixed transport slots with quoted text. No arbitrary model-generated
   keys. Keep full rebuilds separate from the classic incremental budget until
   hybrid preflight and invalidation have independent parity checks.

See [operation and trade-offs](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#hybrid-dreaming).


## 028 · Default to hybrid for full dreams

Amend 027. Keep the journal by default: an observation should not need to
fit a fixed taxonomy immediately to survive a dream. This is a development
default, not permission to deploy or a claim of higher accuracy. Use the same
mode for manual, owner-requested and scheduled full dreams. Existing explicit
`--hybrid` commands still work. Offer `--classic` for the historical comparison.
Keep an explicit incremental policy on classic rather than silently dropping
its cost guard, and reject conflicting flags. Refuse to publish a classic
replacement for an active journal. A switch from classic to hybrid reuses the
original interpretations, not the previous card, and preserves old revisions.
Review model exposure before changing worker versions: the interpreter sees
eligible journal candidates. See [operator guidance](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#hybrid-dreaming).

## 029 · Bound full dreams and opt in to hybrid batch reuse

Amends 028. Keep bare `--incremental` classic so existing commands do not
silently send journal candidates to another role. `--hybrid --incremental`
opts in. Share the actual draft and foundation planning code with preflight;
never price hybrid with classic field counts. Cache only first-level request
matches, not merges, audits, corrections, new foundations or theme selection.
Default CLI `run` and `dream` have a 512-generation circuit breaker unless
explicitly changed. This is an operational bound, not a spend prediction or
a provider billing control. A large deck may legitimately need a higher cap.

Only a checked database-version race gets a fresh automatic attempt, at most
twice after backoff and draining arrivals. Roll back first. Retain only the
request identity, elapsed schedule and spent calls, not any partial results.
A budget failure, provider exception or cancellation must not be disguised
as a source race. See [worker controls](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#incremental-dreaming)
and the [rehearsal](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-hybrid-incremental).

## 030 · Preserve reviewed candidates, not invalidated cards

Retire a dependent revision immediately, including for uncited inputs. Only
consider intact entries from the latest retired journal when their referenced
origins survive. Require fresh evidence and omission checks before retaining
one in a new revision. Never import the old slots, titles, ranking or verdict
as evidence. For redundancy, choose a representative only among narrowly
eligible paraphrases during organization; leave the owner's originals and
one-based indices intact. This trades a little extra review for reversibility.
See [journal continuity](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Journal-continuity).

## 031 · Upgrade an offline snapshot, never a live mount

Originally only the pinned 20 → 21 catalog was supported (extended by 037). Reject older,
mixed and modified stores. Validate the registry and every space on a private
staging copy before publishing to an unused path. Keep the previous build,
config and data together. Restore and upgrade disable collection and rotate
control generations, not consent or credentials. No helper should connect a
restored notebook to inference or a reader automatically. The [maintenance
runbook](../notebook-maintenance.md) distinguishes restoring a matching build
from migrating, supports rollback by switching pairs and lists offline limits.

## 032 · Host enrichment is neither evidence nor a sender credential

Bind WebChat text at preflight. Corroborate the full enriched prompt on the
same run and model at the boundary, match the exact original at dispatch and
require exact final replay before recording. Never trust user-written tags.
The optional memory audience is not an account identifier. Keep the current
memory and context-engine slots installed. [SDK and Gateway checks](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/M14-coexistence)
cover distinct cases; neither implies all model outputs will avoid echoes.

## 033 · Preserve chronology and distinguish assignments from choices

An omitted withdrawal or changed timeframe can invert meaning. Prefer a held
reading to a newly inferred grant. A sibling perspective can veto a risky
claim, never supply someone else's evidence. A requested form alone is not
initiative. Apply these [supplemental checks](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Correction-safety) after
independent evidence review in both dream modes, including named themes.
Conservative English vetoes are imperfect. Measure false holds too.

## 034 · Separate operator, read, write and processing services (superseded by 036)

Keep the scoring image's normal entry point. For the isolated notebook use
a separate pinned [Compose project](../pilot-deployment.md) with role-specific
credentials and no published ports. Only a deliberately enabled worker has a
model network. SQLite needs writable sidecars even on a read-only API.
Health probes should not generate experiences or invoke models. Use two
independent disposable mount pairs for cutover, then verify the exact image
and filesystem on the deployment host. Rendering is not deployment proof.

## 035 · Rehearse on a disposable daemon, not in the SSH workstation

The development image has Docker clients, not a daemon. Do not grant it
access to the host engine. A manual [Gitea test](../pilot-deployment.md)
can use an isolated runner, but the build job and Docker daemon may not
share paths. Keep the real Compose bind mounts and make synthetic fixtures
and socket requests on the daemon side instead. Pin checkout and image,
keep the worker paused, and prove a cold restore independently of switching
back to the original mounts. No publishing, deployment or production data;
this cannot stand in for the target storage and permissions check.

## 036 · One application container, independently enabled processes

Prefer one installation, configuration file, health status and lifecycle over
isolating trusted components of the same SQLite application in separate
containers. Keep operator access, linked reading, capture and learning distinct:
separate sockets, credentials, child environments and notebook permissions.
A Linux supervisor starts web first, optional endpoints next and processing
last. Fail the unit if a required child exits; stop all children on termination.
Do not let a missing reader turn into unattended capture, or a failed worker
look like a healthy deployment. Changes require recreation of the whole unit.

This trades per-container filesystem/network isolation and independent restarts
for simpler operation. Treat all processes as trusted with every mounted file
and, when explicitly attached, the dedicated model network. Default to no
network and no collection. Keep the model server and OpenClaw outside the
application. No database or wire migration. The four-container rehearsal does
not certify this new topology. See the [operator guide](../pilot-deployment.md).

## 037 · Dream #0 is a starting card, not an invented experience

An observer can begin with a name, interests or a description of a relationship
before it has any memories. A synthetic receipt would make those descriptions
look independently witnessed. Replaying the initial card on every dream would
also keep teaching it the same answers. Instead, keep private, append-only
foundation revisions per observer, subject and perspective. Start empty by
default. No new dream runs, salience, journals, vectors or support edges are
created by the editor. It does not enable recall, capture or inference.

Compose the first direct card at read time. Fill only never-displaced unknowns.
The five basic fields are independent; a new preference need not erase a name.
Owner-labelled themes use the remaining slots of the same 15-theme budget,
in owner order, after learned themes. Compare labels by Unicode NFKC, case and
whitespace, not by slot number. Do not guess that two different labels mean
the same thing. A matching learned title retires its seed. When a card fills,
the last unmatched seeds yield first. No elapsed-time decay: unrelated dreams
should not erase a still-useful starting point. A never-challenged value can
persist indefinitely. Synonyms and cross-field contradictions remain open
questions, not evidence for automatic merging.

Record retirements in the same transaction as a successful publication, not
in the incremental cache. Failed dreams cannot consume starting values. A
full rebuild, later null, withdrawal, or edit to another field cannot restore
one that has already yielded. Owner edits are complete snapshots, not merges
with old history. Clearing is not secure deletion. Reconciliation after cold
restore must include owner edits and retirements since the backup.

Only the exact linked pair gets authored values, explicitly marked as such;
Soul is shared across that observer's eligible conversations. Never project
another contact's foundations via a mention. The worker never uses this table
as evidence; this does not prevent an initial description from influencing a
reply later observed as part of a conversation. Reject obvious grant language
as a backstop, not as proof of safety. No foundation can authorize an action.

Schema 22 adds a separate revision table, index and mutation guards. This
extends decision 031's offline-only approach: upgrade a verified schema 20 or
21 copy, never a live mount. Pair the new reader with the matching connector.
See [owner workflow](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#dream-0) and [contract](../../contracts/README.md#owner-notebook-schema-22).

## 038 · Consolidate the visible themes, never the source history

Decision 037 handled exact normalized titles. This optional hybrid pass handles
renaming and overlap *after* the ordinary shortlist and title reviews. It does
not rewrite journal entries, fill vacated slots with lower-ranked guesses, or
feed an old card into the next dream. A new dream can separate learned themes
again. No new model destination, service, vector table or persistent cluster ID.

- **Find candidates cheaply.** Within one notebook, subject and perspective,
  embed complete titled descriptions in groups of at most eight. Compare at
  most 15 visible learned themes, then up to 15 active custom themes with one
  another and the surviving learned themes. Take the union of each item's two
  closest eligible neighbors at cosine ≥0.55. These are trial parameters, not
  measured cutoffs. A crowd of close neighbors may conceal a duplicate.
- **Make a direct judgment.** Classify independent pairs, up to eight per
  generation. The reflector sees learned pairs. The local scorer sees pairs
  containing authored text, separately, after all learned content is fixed.
  Equivalent learned entries keep the higher ranked representative. Do not
  infer A=C from A=B and B=C. Do not flatten different reflection status,
  questions or recognized qualifications in an equivalence/join. Keep merely
  related or uncertain interests separate. Heuristics are English backstops.
- **Combine without inventing a bridge.** Complementary learned entries can
  share the first title only if both intact passages, their citation union and
  the title pass another joint review, including omissions. Otherwise retain
  both. The private verifier checks the two original one-based journal links,
  exact text suffix and ordered citation union. Withdrawal still invalidates the
  whole card; journal recovery is unchanged.
- **Do not guess time.** For learned evolution or conflict review the pair's
  cited readings for explicit direction, never infer it from slot order. If
  unresolved, retain possible developments side by side but withhold a direct
  conflict. The ordinary per-theme reviews already check uncited evidence.
- **Keep authorship separate.** Only strict equivalents among owner themes
  hide the later one as `duplicate`. Reconsider on subsequent enabled dreams;
  editing the theme list clears temporary hiding. A reviewed learned equivalent,
  same-interest evolution or direct conflict retires the corresponding starting
  theme as `developed`, as with an exact title. This is permanent, including
  after withdrawal; false positives matter. Complementary authored text never
  joins a learned claim. Author-only comparisons can update foundation history
  without creating memories or incrementing the learned-card revision count.
- **Reuse narrow decisions.** Incremental workers cache only the relation for
  an exact ordered pair with matching scope, text, citations, model route and
  embedding revision, under the existing worker-local cache limits. Recompute
  neighbors, direction and joint evidence checks. Manual/full dreams clear
  reuse. Budget overruns, invalid vectors or judgments and concurrent edits
  discard the whole plan. Changes publish in the normal dream transaction.

This is off by default because owner descriptions now reach both the configured
embedding endpoint and the scorer. See [operation and limitations](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#semantic-theme-matching).
The offline [fixtures](../../apps/observatory/tests/test_theme_match.py) force
both good and misleading similarities and scripted model replies. They test
routing, provenance, split/merge behavior, rollback and reuse, not recall,
false-merge rates or model quality. Calibrate with a labeled comparison set
(including near misses and reversals) before considering a default change.

## 039 · One provider/model syntax, one credential binding per notebook role

**Decision.** In explicit role mode, every notebook model assignment uses
`provider/model`. Split only on the first slash. `llama` means the approved
llama.cpp-compatible service and `openai` means the direct OpenAI API. These
identifiers select models, not URLs, secrets, thinking settings or Gateway
aliases. The task determines which endpoint and response shape to use. The
operator must choose a compatible model for each role, including embedding.

**Why.** An intake/reflector pair alone cannot express independent review,
salience, or handling of authored text. Our synthetic comparison needed
in-memory overrides that the original container could not reproduce. A
provider-wide key also collapses distinct permissions and usage attribution
when several jobs choose the same model. We need reproducible settings, not
an experimental patch or a provider-specific exception for each new stage.

**Consequences.** All ten [roles](../pilot-deployment.md#per-role-models) have
independent, operator-owned model/key files outside notebook data. Credentials
are selected by role, never by model name alone. No fallback, no inherited
provider keys, no sending an uncertain classification to another role. A
change of provider or model requires explicit credential submission. A worker
restart loads a fresh set; caches do not survive it. Embedder revision includes
the provider. Switching routes may require offline reindexing before learning.

External processing requires both explicit consent and the outbound overlay;
model identifiers never grant network access. Embeddings and classification may
include raw text; semantic matching can expose owner wording to two roles.
Keep both processing and matching off by default. Legacy local and existing
standalone Gateway modes remain separate and available; Gateway-managed auth
is not a substitute for a role key. At this stage the pilot reader used no query model; decision 043 adds
separate opt-in semantic retrieval. This decision covers the notebook worker, not a new scoring-web API,
Distillery, Forge, or permission to process any data.

## 040 · Hold stale cards regardless of intake path

An ordinary human update could appear beside an older standing preference. Freshness now follows accepted publication per subject and view, not the presence of an episode relation. Pending and held partner accounts withhold their affected perspective. A failed dream retains history but cannot make it fresh. A conservative, bounded conflict check also covers archive expansion. One unambiguous accepted partner restriction pending its first dream may take a normal snippet slot verbatim. This does not infer new permission. Unrelated material can be suppressed; English cues are incomplete. See [correction checks](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Correction-safety).

## 041 · Do not confuse topic overlap with a direction of change

A correct evolution label did not establish which side was current. Exact custom titles and slot pressure now shadow starts only during projection. The ambiguous historical same-title case can withhold both. A semantic conflict/evolution needs a verified direction and explicit current evidence before consuming an authored theme. The extra comparison uses the existing authorized authored route, not the learned reviewer. Uncertainty may leave two different titles visible. Preserve existing tombstones, basic-field retirement and verified equivalence. No automatic rewriting of past decisions.

## 042 · Separate owner presentation from learned evidence

Optional initial cards and a first contact belong to creation so the first read need not wait for an invented interaction. Save the initial values with the identities, before publishing a space. The direct-card editor stores versioned adjustments, not forged citations. Reference the actual learned revision: slot numbers alone can change meaning. Clear hides, reset removes a display edit, withdrawal removes eligibility. No additional permissions. Matching builds are necessary even when the schema number is unchanged.

## 043 · Configure the packaged path and key reuse to its real model

The packaged reader used no query model even when the worker embedded everything. Keep lexical-only reads available and require separate semantic consent for one space. A worker's external approval is not live-cue approval. Make similarity, scheduled reuse and per-role generation limits operator choices. A local origin change must not silently forward existing credentials. Keep the setup worksheet separate from secret handling. Score reuse follows the actual scorer, nonsecret settings, destination and revision rather than the interpretation route. This can cause a one-time rescore; budget separately from reflection.

## 044 · Make the reviewed ZIP a usable handoff

An evaluation-only ZIP and two answers to the same normalized prompt could be labelled valid by Distillery and rejected by Forge. Reject these, inconsistent splits, malformed content and oversized archives before recording an export. Test the same fixtures across both applications, but retain independent importer checks. No runtime coupling, approval automation or transfer of source lineage to workers.
