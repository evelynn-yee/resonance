# Resonance

**[Observatory and OpenClaw manual](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Home)** · [Complete documentation library](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Library). [Choose a build](#choose-a-build) before installing.

**Can an AI learn from an experience without having to recall the conversation that taught it?**

> **Ren:** Rough day.
> **Mira:** Want me to sit here with you?

One short exchange might suggest that Mira likes to listen rather than give advice.
Then, a little later:

> **Ren:** Please give me steps to repair the lens.
> **Mira:** First cap it, then check the threads.

A rule like *Mira never gives advice* would make her worse at helping Ren.
A better guess is that she notices **whether someone asked for a solution**.

These invented scenes come from *Night Shift*, the exercise included in Distillery.
They give us three different problems. Which experiences are worth keeping?
What can we reasonably infer from them? Would a model apply that lesson in a
new situation, or just repeat the words about the lens?

Resonance is a self-hosted research project built around those questions.
We're testing two ways the past might matter: looking up an editable record
of what happened, and learning a tendency that carries over to a new context.
We don't yet know how reliably the second works.

## Three tools, three decisions

1. **[Observatory](apps/observatory/README.md) · What should we remember?** Inspect
   how a memory processor handles observations, conflicting evidence
   and uncertainty. Try its 18 preset cases without a model. The separate
   [development notebook](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first) manages spaces, account links
   and optional starting cards alongside learned ones. Schema 22 starts on new mounts or a
   [verified offline copy](docs/notebook-maintenance.md) of schema 20 or 21.
   Keep earlier databases with their original build.
2. **[Distillery](apps/distillery/README.md) · What could we learn?** Read a proposed
   interpretation next to its counterexamples. Revise or reject it, then review
   individual training examples before exporting them.
3. **[Forge](apps/forge/README.md) · Did the lesson transfer?** Send a reviewed
   dataset to a training worker and compare responses with and without an adapter,
   a small set of changes loaded alongside a base model.

Each application runs independently. **Local experiments can use your own
material.** Use invented examples for contributions and keep personal datasets
and outputs outside the checkout. See [data handling](SECURITY.md). The sample
workflows still work entirely offline with invented data.
Observatory does not send memories to Distillery. That connection is simulated.
Distillery can export a ZIP that Forge imports manually. No step deploys a model.

## Choose a build

- **Published Observatory 0.5.1:** scoring exercises only. Follow the README
  included with that release, not the notebook instructions on `develop`.
- **Development source or a [beta](docs/betas.md) of this revision:** the web
  app also includes the schema 22 notebook. The default Compose stack starts
  neither the notebook worker nor the OpenClaw reader or writer.
- **[Private notebook pilot](docs/pilot-deployment.md):** a separate build
  runs one container with independently enabled roles. Start with the web
  interface only. The [OpenClaw plugin](plugins/openclaw-observatory/README.md)
  runs in the host, not in that container.

Conversation capture is off by default. It requires a verified identity,
a separate writer and per-space permission. Human-only capture queues the
original message for screening. Episode capture additionally requires explicit
permission to include the final visible reply. Neither mode trains a model.

## Where to begin

- **Curious about the idea?** Read the [research overview](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Research-overview)
  and the [first experiment](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Research-journal). No installation required.
- **Want to try it?** Follow the [offline walkthrough](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Getting-started).
  Start with Distillery alone; you don't need a GPU, model or API key.
- **Interested in the engineering?** See the [architecture](docs/architecture.md),
  [data contracts](contracts/README.md) and [design decisions](docs/decisions/README.md).
- **Following progress?** Read the [roadmap](ROADMAP.md), [change log](CHANGELOG.md)
  and [research journal](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Research-journal).

### Versioned operating guides

- [Notebook pilot](docs/pilot-deployment.md) · [Unraid quick start](apps/observatory/deploy/unraid.md) · [Cold backup, upgrade and restore](docs/notebook-maintenance.md)
- [OpenClaw setup and offline checks](plugins/openclaw-observatory/README.md) · [Owner API](contracts/README.md#owner-notebook-schema-22)

[Deployment](deploy/README.md) · [Testing and contributions](CONTRIBUTING.md) ·
[Privacy and security](SECURITY.md) · [Gitea releases](docs/releases.md) · [Development betas](docs/betas.md)

## Licensing

[Software: AGPL-3.0-only](LICENSE) · [Research, documentation and original diagrams: CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0)

Private memories and personal datasets are not included. See the
[licensing guide](LICENSING.md) for attribution, source and third-party terms.
