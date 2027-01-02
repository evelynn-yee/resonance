# Observatory · Unreleased changes since 0.5.1

**Owner notebook · schema 22.** [Install on fresh mounts](README.md#fresh-install).
[Cold backup, validation and restore](README.md#cold-backup-and-restore)
require the same build. No upgrades. Record the commit and image ID, not just
the unchanged version label.

- `/` and `/notebook` open the same notebook. The scoring dashboard, jobs and
  intake API are gone. The source web command starts no worker or connector sockets.
- The same image includes the supervisor, worker, reader and writer. The matching
  ZIP starts only the owner notebook until additional roles are configured.
  The worker uses ten per-role bindings. Direct OpenAI processing and live
  cue embeddings require separate authorization. Model setup only prepares
  commands.
- Use `unified` with exact account links. Read access never implies capture.
  Including the final assistant reply requires explicit episode permission.
- **Dream now** and scheduled dreams reuse eligible work in the running worker.
  No schedule is enabled by default. **Full rebuild** bypasses salience and
  reduction caches without reinterpreting reports or rewriting history.
  Both paths publish cited foundations, themes and an owner-only journal.

## Published 0.5.1 · First Resonance pilot

The first standalone release included a source build and registry override. Its review queue used invented
observations and optional local llama.cpp inference. It did not contain the
notebook. For that release only, follow the README shipped in the original ZIP.
