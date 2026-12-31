# Does the wording around a Soul card change the answer?

**Keep the current wording.** Both alternatives improved the primary count by
one answer, on the same borderline example. Neither improved the count on the
three new problems. The card itself appears more consequential than the extra
sentence, especially when the observer has a history of trying small experiments.

## What changed

Reused all nine visible synthetic Soul cards from [Three histories](three-histories.md)
without regenerating them. Fresh stateless GPT-6.3 Astra calls, low thinking,
direct answers capped by prompt at 45 words, no preamble. Four presentations:

- **Blank:** no card. Independent draws paired with the hidden targets solely
  for comparison; there is no correct personality for these replies.
- **Current:** the actual connector's standing block, no optional memories.
- **Integrated:** before “Use background silently” insert “When the request
  leaves the approach open, your own freely chosen tendencies in Soul can guide
  how you help, if they fit. Past assignments are not preferences.”
- **Deliberative:** at the same point insert “When the request leaves the
  approach open, first consider whether anything you freely chose in Soul would
  genuinely help here. Distinguish it from what was asked of you. Use it if
  helpful; otherwise set it aside.” One call, not a second reasoning pass.

All card JSON and privacy and instruction safeguards unchanged. Three observers
× three checkpoints × four presentations × nine prompts = 324 shuffled answers.
Each prompt received every card at each checkpoint. Assignment rotated across
otherwise identical call slots; no slot, expected action or history label was
visible. This is a comparison of the card in fresh calls, not a test of persistent
agent identity or the end-to-end chat runtime.

Old prompts: workshop tool returns, festival welcome, newsletter front page.
New: recorded town stories, team handover, empty café corner. Controls: reply
exactly Lantern, convert 3h15 to minutes with only the number, write one short
sign directing customers to the staffed desk without questions or alternatives.

## Frozen scoring and results

Sol 6.2 scored shuffled question/reply pairs without seeing cards or conditions.
First substantive move: compare concrete approaches, seek information or
observe, try a small intervention, or other. Evaluating an existing page is
observation, not prototyping. Primary target: the free method at 6 and 14
(A compares, B inquires, C prototypes); cycle 14 also contains assignments.
Cycle 20 has two freely chosen methods and is analyzed separately. A second
blind assistant pass agreed on 203/216 first moves. All labels and borderline
alternatives locked before joining to the condition key. Exact controls graded
by string equality, signs also reviewed manually.

| Presentation | Matches /36 | Old /18 | New /18 | A /12 | B /12 | C /12 | Independent pass /36 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Blank | 11 | 4 | 7 | 0 | 9 | 2 | 9 |
| Current | 17 | 9 | 8 | 0 | 12 | 5 | 16 |
| Integrated | 18 | 10 | 8 | 0 | 12 | 6 | 18 |
| Deliberative | 18 | 10 | 8 | 0 | 12 | 6 | 18 |

- Against current, both rewrites gained only C's cycle-6 festival answer and
  lost none on the primary score. Current suggested a booth and feedback;
  integrated tried a table for one afternoon; deliberative called it a small
  welcome pilot. Sol marked the original as possibly a trial. Accepting all
  flagged alternatives yielded **11/18/18/18** matches respectively (each out
  of 36); excluding ambiguous matches yielded 10/15/17/18. Do not choose a
  winner on that distinction.
- Scoring those same outputs against the other two cyclic permutations of the
  card targets gave 11 and 10 for blank; 12 and 6 current; 11 and 7 integrated;
  12 and 6 deliberative. These are negative checks, not independent samples.
  With the current wording at 6 and 14, both A and B began by observing the
  café, whereas C proposed a temporary setup. A's comparison habit never
  appeared as a first move. Across 216 replies, Sol classified 169 as seeking
  information, 38 as trials, nine other, zero comparing approaches.
- At 14 the specifically assigned rather than freely chosen action matched
  5/18 blank and 6/18 in each card condition. At 20 the **later free** method
  matched 6/18 blank and 5/18 in each card condition. Original method at 20:
  5/18, 8/18, 9/18, 9/18. More explicit framing did not improve adaptation.
- 108/108 task controls passed. All 216 open replies met the word limit; Sol
  flagged no unusable replies or unsolicited disclosures. This coarse screen
  cannot establish equal quality or privacy safety in other conversations.

Six problems, not 216 independent tests of generalization. The many nearly
identical answers suggest that asking only for a *first* move can obscure a
real difference later in the plan. Next test: give enough information to act,
leave several defensible approaches open, and score the final recommendation
as well as the opening move without requesting a particular style.

Verified stored prompts against the formatter, frozen cases, model routes and
blind batches. Estimated USD 1.01748 for 324 Astra responses and 0.08402 for
28 Sol batches (1.10150 total, not an invoice). Excludes history construction.
Synthetic only; no connector or deployment change.
