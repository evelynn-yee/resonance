# M14 · Memory coexistence at dispatch

**Isolated SDK and Gateway rehearsals, not production clearance.** Keep the connector off on
live profiles. The question was whether a private notebook can use the current
human message while other memory remains available, without making those
other sources part of a new observation. No real users, personal memory or model service were involved.
The separate embedded Gateway case below used an HTTP recorder on loopback.

## Why the previous check missed normal turns

On OpenClaw **2026.12.14**, Active Memory can add context even when there is
nothing to retrieve. Its no-recall-intent path prepends a *skipped* notice.
The old connector checked the final user text for wrappers and correctly
refused to call the reader. Deleting a recognizable tag would instead let
text in the message decide where the human's words began.

The [combined test](../plugins/openclaw-observatory/tests/m14-coexistence.js)
registers Active Memory first. The SDK nevertheless ran these phases in order:

1. Observatory's ordinary `before_prompt_build` receives the unmerged prompt.
   It contributes no context. On WebChat it binds the cleaned prompt's length
   and SHA-256 digest and, if supplied, the current message ID digest and
   model destination. An additional `currentUserMessage` must agree. These
   fields are not identity or permission. The existing clean-turn preflight,
   run, session, sender, route and origin checks remain necessary.
2. Active Memory registers `before_prompt_build` with `requiresToolAuthority`.
   The SDK runs that phase separately, after the ordinary hooks. It can add
   `prependContext` using the available memory tools. Both the real skip notice
   and a trigger hit were seen on the built prompt. Hook registration order
   is not the solution.
3. The pinned embedded runner notifies `llm_input` with the model-boundary
   prompt. Its observer is **not awaited**. Observatory records only a digest
   and destination, not the prompt or history. This is corroboration, not
   a grant. A missing or late notification cannot authorize enrichment.
4. At `before_model_request` the source and outgoing user text must be identical.
   For an enriched WebChat request, the **whole** text must also match the
   boundary digest and destination. After the existing transport envelope,
   the unique final paragraph sequence must equal the exact preflight text,
   separated from a nonempty prepend by two newlines. Require a plain,
   externally sourced human message, verified profile and a stable host
   idempotency key. No tag matching establishes the boundary. An ambiguous
   duplicate, appended context, changed prompt, missing proof or unsupported
   shape skips the lookup. The ordinary unchanged WebChat path needs the
   original prompt but no additional notification. Discord and peer messages
   do not gain an enriched path.
5. Only the verified original supplies the cue (usual 2,000-unit limit).
   Enriched turns omit the optional prior-exchange cue. The connector adds
   the complete cards to the outgoing copy, leaving Active Memory's context,
   the actual question, tool results and policy intact. A continuation or
   retry rechecks the locked turn and reads again. No stored projection or
   cached read substitutes for fresh authorization.
6. At `agent_end`, enriched capture requires the **same** source ID digest,
   exact original human body and exact version-1 replay of the complete
   pre-Observatory projection without the transport envelope. Neither the
   enriched text as the human body nor a plain-text replacement projection
   is accepted. A dispatch projection is never accepted as an original.
   Plain WebChat replay still requires equality with the saved plain text.
   The [existing capture and episode conditions](../plugins/openclaw-observatory/README.md#optional-observation-of-successful-user-turns)
   apply independently, including the first binding and all subsequent reads.

## Reproduce offline

Use a private local temporary filesystem, Node 24.22.1, `timeout`, the
existing [Observatory test environment](../CONTRIBUTING.md), OpenClaw
2026.12.14 including its bundled plugin entries, and Lossless Claw 1.3.0.
Run from the repository root without other opt-in flags:

```sh
OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw \
  TEST_COEXISTENCE=1 scripts/test-openclaw
```

The runner creates private scratch homes, clears the child environment,
initializes synthetic SDK state and removes the scratch tree on exit. It
uses local Unix sockets only for the notebook fixtures. No installation,
existing workspace, profile, tokens, service, or inference is needed.

### Observed results

The combined run made **10 reader requests and 4 accepted fixture episodes**.
These are socket counts, not retained notebook records. Every cue and every
captured human body matched the invented user text; no policy, prior message,
Active Memory notice, card, or tool output appeared in those fields.

| Synthetic turn | Reads | Episodes | Request result |
| --- | ---: | ---: | --- |
| Ordinary, Active Memory skip | 1 | 1 | Both layers, one copy each |
| Trigger hit, tool continuation, retry | 3 | 1 | Fresh read each time, same user, tool untouched |
| Reader 503, then successful retry | 2 | 0 | No cached fallback; later read cannot grant capture |
| Recall hidden on retry | 2 | 0 | No second projection or capture |
| Session changes after build | 0 | 0 | Rejected, no carry-over |
| Next turn with assembled Lossless history | 1 | 1 | Same thread; no carried card |
| Fresh session ID and empty history | 1 | 1 | Different thread, no previous conversation |
| Connector off, Active Memory hit | 0 | 0 | Host memory still present; no Observatory hooks |

- Compared the complete rendered standing JSON with the fixture, including
  all 45 dynamic theme slots, a long multibyte field and its qualification.
  Checked all three introductions, optional memory and mention, and unchanged
  non-target payload fields. Both `messages` and `input` have adapter tests;
  the combined SDK run uses `messages`.
- The installed Lossless engine ingested a synthetic SDK transcript and
  assembled history used by the next turn. Early Active Memory context **was
  present in replay metadata**, not visible content. No Observatory markers
  appeared in the checked transcript, assembled objects, Lossless messages
  or message parts. The separate [retention suite](openclaw-connector.md#lossless-claw-retention-experiment)
  also passed write, forced compaction and reopen, including a deliberately
  visible echo. It does not compact the combined scenario.
- The real memory-core `MemoryIndexManager` indexed two scratch notes. A
  fixture-only embedding factory supplied four-dimensional vectors. A native
  test slot forwarded searches to the manager and marked a fixture hit as
  trigger-eligible. Active Memory used lexical search; a separate nonlexical
  query returned the target only with vectors enabled. No card markers reached
  the recorded queries or embedding inputs. The [companion control](../plugins/openclaw-observatory/tests/m14-semantic.js)
  checked two nonlexical matches before, during and after lookup and on reopen.
  The reviewed `USER.md` hook received synthetic bootstrap data; its filtered
  copy reached the policy while the source file and memory note stayed intact.

## Additional embedded Gateway check

```sh
OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw \
  TEST_UNIFIED=1 TEST_EPISODES=1 TEST_MEMORY_HOST=1 TEST_COEXISTENCE=1 scripts/test-openclaw
```

`TEST_MEMORY_HOST` starts a second, disposable local Gateway in a fresh home.
It selects the real built-in memory slot (no embedding service), Active Memory
and Lossless Claw. The trusted-proxy principals, profiles, workstation and
receipts are invented. A loopback HTTP recorder replaces inference. Compare
that with the SDK's actual indexing and deterministic vector tests above.
The Gateway case verifies the skip path; the SDK case also triggers retrieval.
Use a local temporary filesystem with reliable SQLite and sidecar file identity.

The built-in slot did not supply `memoryAudience` here; the native probe slot
supplied owner-private or conversation. The fixture asserts each separately.
Trusted profile, origin, current route and account link, **not** the label,
determine the sender. Six reader requests, four card-bearing dispatches and
two clean human episodes were observed. Unlinked profiles got no cards; CLI
conflict, cron and titles did not teach. The first owner turn carried all three
headings, its optional memory and the real skip notice. The next session and
its tool continuation correctly withheld Person, Relationship and optional
partner readings because that first episode was still ungrouped. The peer
received only its own linked perspective. The actual end replay stored the
original human text and final reply, not projected notes or tool output.
Lossless stored messages without the direct Observatory projection. Shutdown
completed cleanly. No changes were made to an installed profile.

## Limits and next gate

The public SDK harness actually merged the plugin results. Its input range is
an assertion in the test, **not** an input to the connector. Inspection of the
pinned embedded path showed that it builds its own `{prompt, messages}` event;
it does not guarantee the generic harness's optional current-user fields.
The test supplied channel/profile facts, tool availability, the boundary
notification, request and replay shapes, notebook replies and trigger metadata.
It did not test live slot selection, model-based deep recall, genuine embeddings,
network transport, or actual provider dispatch. A positive replay cannot show
that a real channel supplies the same evidence or delivers a request.

The disposable host verified embedded timing, replay and request shapes on
this pinned version only. Repeat both checks after any host/plugin change.
Missing or late proof, unsupported spans or ambiguous normalization still
skip the read. This does not certify a different host, inference provider,
production permissions, deep recall or the deployment itself. Finish the
[private container rehearsal](pilot-deployment.md) before any live test.

This is a check against **direct reinjection**, not an echo detector. Visible
answers can repeat private information and become history or authorized episode
text. The host's own early context can persist. Turning the connector off does
not erase previously disclosed copies or revoke access granted elsewhere.
