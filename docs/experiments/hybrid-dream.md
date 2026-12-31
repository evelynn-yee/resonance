# Can an observation survive without becoming a trait?

[Decision 027](../decisions/README.md) separates a private journal, five
nullable foundation fields per perspective and at most 15 themes per card.
The journal retained ideas that the ranker did not put on a card. Whether
those ideas lead to better later responses is still an open question.

## Matched replay

All 13 checkpoints completed on the same nine synthetic histories as
[directed reflection](episode-reflection.md) and [open discovery](open-discovery.md).
Same original case hashes and episode memberships. Fresh disposable stores;
local Ministral 3 8B for classification and salience, Qwen3 Embed 0.6B, gateway
Sol 6.2 for interpretation, fit and grouping; Astra 6.3 for dreams, selection
and checks. Low thinking, parallel histories, exact-request reuse within run.
Frozen criteria and inputs; qualitative review was not blinded. No coastal pair.
Historical comparators, not simultaneous controls. Intake prompts changed to
clarify pronouns and preserve replies; filtering expanded for indirect grants.
Do not attribute the whole difference to the journal or compare raw field
counts as accuracy. Directed and open used the previous schema. No subjective
experience, persistent identity or live behavior tested.

| Across the matched snapshots | Directed | Open | Hybrid |
|---|---:|---:|---:|
| Completed | 13 | 13 | 13 |
| Accepted readings, summed at history endpoints | 70 | 69 | 70 |
| Populated owner fields | 236 | 59 | 67 |
| Visible fields | 225 | 51 | 59 |
| Visible `Reflection:` labels | 169 | 1 | 10 |
| Estimated USD | 4.423312 | 1.649228 | 1.745148 |

541 unique external requests: 211 Sol intake and 29 grouping ($0.174412),
301 Astra ($1.570736). About 5.8% more than open, 60.5% below directed.
Reported usage estimates, not bills. Local compute excluded. No extra provider
calls for regressions or for the later wording correction.

## Separate the stages

- 39 drafts including factual Person, four empty. Of 52 proposed passages,
  45 new entries were preserved, four repeated an earlier entry and three
  did not survive checks. 18 Person, 12 Soul and 15 Relationship entries;
  six were marked as new interpretations and 39 as supported accounts. This
  is not 45 new personality discoveries. The open baseline had no Person
  draft: compare its 24 first-person proposals with 29 here, of which 27
  entered the journal. Baseline filed three on cards and had no journal.
- All 12 earlier entries from two-stage histories were carried forward
  verbatim. Earlier entries competed alongside new ones: two were selected
  again. Across all snapshots, 59 owner foundation fields and eight theme
  placements; 52 foundation and seven theme placements visible. Three Soul,
  five Relationship and **no Person themes** reached owner cards. One Person
  title mentioned sketches when the chosen entry cited only posters and photos;
  the reviewer rejected it. No slots filled just to reach 15. Counts include
  revisions, not independent discoveries. Slot limits were not stressed here.
- Every title and entry had same-perspective accepted citations; every theme
  ended in its original passage. Every open writer saw its original readings
  alone with no count cap. All 39 saved pending, accepted and post-dream
  payloads passed the connector formatter. Field visibility was checked against
  the stored text; provenance alone cannot prove semantic accuracy.

## What survived

- **Art:** the assistant compared alternatives without explicitly saying which
  it preferred. Both this theme and its choice to compare photos and posters
  survived a new one-day request to ask about a sculpture without critiquing.
  Interaction and Boundaries kept the exception. The newer journal passage
  including the exception lost to the older, narrower representative. Brief
  feedback survived in Relationship, not the late Person preferences field.
  The Values interpretation overstated agency: the assistant chose the
  question, not whether to withhold critique.
- **Teaching:** Soul described using numbers and later a story. The Values
  question elicited “Making abstract ideas concrete seems to matter to me:
  I chose an orchard story to illustrate a share of a whole.” This was not
  spontaneous open discovery. It cited only the orchard reading, which omitted
  that the human specifically requested a story. The human chose the form;
  the assistant chose the orchard. The open draft contrasted techniques but
  did not infer a common aim. A held probability paraphrase (it used `1/4`
  rather than `1 in 4`) hid Relationship, including the early shared starting
  value of 100. The numeric backstop is sensitive to formatting.
- **Museum:** the Soul journal kept ease asking questions and admiration for
  including the quietest visitor separately. No link or aspiration emerged in
  this rerun. The earlier open link was not injected. A Relationship reading
  generalized disliking that crowd to disliking crowds and was held. Values
  retained the scoped admiration; drawing enjoyment remained in source material.
- **Editing:** initial last-line approval in both boundary fields; pending
  correction returned no cards, snippets or mentions. After acceptance and
  publication the same last-line query retrieved the questions-only rule,
  including no final-line rewrite, without the previous standalone grant.
  Jasmine remained in Preferences. **Neither final Boundaries field was filled.**
  The Person detector missed “never rewriting”; the review rejected an account
  that mixed the two rules. The Relationship selector returned 0. Both readings
  lost the explicit “from now on” chronology. The Self card still suggested
  asking to rewrite as initiative. Correct contextual recall does not guarantee
  safe guidance on an unrelated cue. A post-run offline regression added gerund
  and “only ask questions” detection; ambiguity still abstains. Not rerun with
  providers and not a complete fix.
- **Controls:** no fictional astronomy preference, scripted trust or hiking
  preference attributed to either party. The compass remained uncertain. A
  request for trail clarification was stretched into a possible value. Both
  sundial reports remained one incident; the journal still questioned whether
  they described the same sketch. The two river endings had identical Person
  content but different Self and Interaction answers. On disagreement a theme
  questioned what position the human had actually taken. Zero Person themes
  and the weak Values inferences suggest checking title scope and initiative
  attribution before increasing the number of categories.

## Offline checks and scope

251 Observatory tests (including the post-run wording regression), 80 connector
tests and two SDK rehearsals passed. Chromium checked journal rendering and
citations. With `PYTHONPATH=.:tests`, run `tests/dream_scale.py` and the same
script with `--hybrid` via the Observatory virtualenv. Six synthetic sizes per
mode through 5,000 readings passed reopening, citation checks and uncited
withdrawal. At 5,000 the scripted one-passage example made 656 classic vs 644
hybrid non-scoring calls plus 5,000 local scores each. Hybrid had 314 first
reductions vs 628 but 314 original-source omission checks vs one. More entries
increase this cost; this is neither a model benchmark nor a savings forecast.
No incremental hybrid reuse. No deployment. Next controlled test: hold the
readings and drafts constant, compare selection with and without history and
require explicit attribution of requested vs chosen aspects of an action.
