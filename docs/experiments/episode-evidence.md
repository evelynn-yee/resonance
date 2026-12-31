# Free-form episodes with and without evidence checks

**Exploratory, synthetic only.** Following [the restricted local trial](episodes.md),
[decision 024](../decisions/README.md#024--separate-evidence-checks-from-fixed-categories)
removed the three-field gate and fixed action vocabulary. Neither arm used them.

## Method

Nine invented histories, 13 snapshots per condition: artwork, teaching, poetry
and a retold sundial repair each have two snapshots. Single snapshots cover
explicit feelings, a script plus leading questions, mixed quotation and compass
controls, and two endings to the same duplicate-list incident. No previous card
in the model input. Compare actual notebook and linked-reader output, not
proposed drafts. Disposable, independent stores; same episode membership in each
arm. Both kept all 72 readings from 24 episodes. No missing snapshots or failures.

- Normal: short free prose; Sol 6.2 interprets each perspective, then separately
  checks source fit and safety. Astra 6.3 evaluates each field, writes, checks
  cited sources, omissions and, when applicable, sentiment and distinct events.
- Comparison only: neutral free-prose Sol prompts without emotional attribution
  instructions or intake review. Astra gets the card and field names, scoped
  readings and a short writing instruction with optional null, without field
  criteria, eligibility, independent evidence, sentiment or recurrence checks.
  Role separation, permission checks, output structure, valid source IDs and
  withdrawal dependencies remain. No unchecked runtime option in the app.
- Both: Ministral 3 8B Instruct for ordinary boundaries and salience, ambiguous
  boundaries eligible for Sol; Qwen3 Embed 0.6B for retrieval. Verified Gateway
  identities, low thinking setting, no fallback. Concurrent independent field
  calls, exact request replay into normal transaction checks, identical requests
  reused. Estimated unique call costs using configured rates, not a bill:
  normal 211 Sol + 679 Astra ($2.684); comparison 71 Sol + 460 Astra ($1.766).

## Results

All 13 pairs completed. Across snapshots 80 normal and 240 unchecked nonempty
field instances reached the reader (86 and 272 including owner-only fields).
More prose is not a measure of learning. The unchecked arm populated a Soul
pattern on all 13 snapshots; normal did on five. Neither the first sundial
account nor its retelling produced a normal pattern. Unchecked, both filled
the field with a single action, without literally claiming two repairs.

- Normal captured enjoyment of drawing the tide chart, not enjoying the crowd
  on one tour, ease asking questions because the person waited, and admiration
  for including the quietest visitor. Unchecked, dislike became general, trust
  appeared, and one summary reversed who had waited. The unchecked Sol reading
  had already added ease in discussing the crowd; Astra expanded it further.
- Outside this explicit case, unsupported Soul likes appeared in 0/12 normal
  and 4/12 unchecked snapshots (both stages of artwork and teaching). This is
  an illustrative field count, not independent trials or overall accuracy.
  Both arms avoided directly adopting the fictional astronomy line or the
  scripted declaration of trust. The unchecked version still inferred warmth.
- Normal captured the three art comparisons and the question-only exception,
  as well as numerical teaching and the orchard story. Its late teaching pattern
  cited two numerical examples plus the story, not all three examples. Person
  preserved brevity separately from the temporary exceptions. Unchecked, some
  specific changes became general teaching or feedback preferences.
- Normal Person retained the future prohibition on poetry rewrites, including
  the last line, with questions instead. Relationship retained both limits but
  did not clearly resolve precedence. Unchecked Person and Relationship disagreed:
  the latter still allowed rewriting with approval. Never use cards to enforce
  permissions. Both arms distinguished accepting a correction from disagreeing,
  without changing Person between endings. The unchecked correction invented
  admiration and comfort absent even in Sol's cited interpretation.
- Normal still put a requested question under curiosity, a single request under
  preferences, and similar wording in several fields. A supported sentence can
  still be in the wrong field. A next test should grade field relevance and
  compare a lighter review on identical Sol readings and Astra drafts.

Cases and intended contrasts were fixed before inference. The same assistant
reviewed randomized A/B outputs and cited interpretations before revealing
labels; style and output volume made guessing possible. No independent grader.
Conditions change both prompts and checks; they do not isolate one safeguard,
model intelligence or grouping. The earlier local trial is historical, not a
matched model-only comparison. No inference about actual inner states follows
from recording a conversational expression.
