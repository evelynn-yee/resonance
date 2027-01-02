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

1. **[Observatory](apps/observatory/README.md) · What should we remember?** Create an
   [notebook](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first) for an observer, link accounts and record what someone said. Inspect
   how a worker interprets reports and builds a cited view of the observer,
   a person or their relationship. Correct or withdraw a source when needed.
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

Start Observatory with **two new, empty mounts** for schema 22. Record the
exact commit and image ID; a version label alone cannot identify a compatible
build. [Cold recovery](docs/notebook-maintenance.md) restores a matched pair
with the same build only. There is no upgrade path.

**One Observatory image.** Use the [channel ZIP](docs/betas.md) and its
[Unraid instructions](apps/observatory/deploy/unraid.md). Protected `develop`
builds `:beta`; protected `main` builds `:latest`. The ZIP pins the exact
build, not a moving tag. The old 0.5.1 release predates this notebook.

The notebook starts alone. Enable the [worker and private connector
sockets](docs/pilot-deployment.md) as needed in that same container.
The [OpenClaw plugin](plugins/openclaw-observatory/README.md) runs separately
in the host. For local development, the [source quick start](apps/observatory/README.md)
serves only the web interface. Reports wait for a worker.

Conversation capture is off by default. It requires a verified identity,
a successful bound read, a separate writer and per-space permission. Human-only capture queues the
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

- [Supervised service](docs/pilot-deployment.md) · [Unraid quick start](apps/observatory/deploy/unraid.md) · [Cold backup, validation and restore](docs/notebook-maintenance.md)
- [OpenClaw setup and offline checks](plugins/openclaw-observatory/README.md) · [Owner API](contracts/README.md#owner-notebook-schema-22)

[Deployment](deploy/README.md) · [Testing and contributions](CONTRIBUTING.md) ·
[Privacy and security](SECURITY.md) · [Gitea releases](docs/releases.md) · [Image channels](docs/betas.md)

## Licensing

[Software: AGPL-3.0-only](LICENSE) · [Research, documentation and original diagrams: CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0)

Private memories and personal datasets are not included. See the
[licensing guide](LICENSING.md) for attribution, source and third-party terms.
