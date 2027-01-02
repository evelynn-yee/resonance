# Observatory · cold notebook maintenance

Use `python -m observatory.maintenance` from the **schema 22 maintenance build** in `apps/observatory`. This is an offline operator tool, not a startup migration, API or scheduled task. It handles the registry and every space together. Normal services still refuse other schemas. For a new installation use fresh mounts.

| Command | Input | Result |
| --- | --- | --- |
| `backup` | stopped root config and data, one schema (20, 21 or 22) throughout | exact private copy plus `manifest.json` (`observatory-cold-v1`) |
| `validate` | backup and expected source build | checks a disposable copy; no output directory |
| `restore` | validated backup and matching build ID | new pair at the original schema, capture off |
| `upgrade` | validated schema 20 or 21 backup and distinct pinned 22 build | new schema 22 pair, capture off; never overwrites or downgrades |

**Do not start an app on the backup.** The backup preserves the original control flags. Only `restore` and `upgrade` clear capture, including episode capture where available, and replace the control generation in every database. This avoids deliberately replaying a generation used after an older snapshot. Recall visibility, pauses, queued work, dream requests, account links and compaction policy otherwise survive. Old permissions are **not** new consent.

**Web-only is not a guarantee of no inference.** The web service starts the
separate dashboard scoring queue. Pause live scoring before shutdown, review
pending jobs and saved destinations and isolate the network before reopening
a copy. The cold maintenance commands themselves make no provider requests.
Rebuilding an embedding index is a **separate provider operation**, not part
of `upgrade`. See **Changing the embedding space** in `docs/pilot-deployment.md`
(`operator-guide.md` in the starter).

**Limits of validation:** a successful check is not a complete audit of
withdrawal history. In particular, missing support links on classic cards
can go undetected. Before reconnecting a restored copy, reconcile it against
your independent record of corrections and withdrawals. Keep it isolated if
any expected retirement is missing.

## Before copying

1. Inventory the exact running build, matching worker and connector, deployment configuration, credentials, model/revision, and named mounts. Preserve these privately outside the snapshot. A full lowercase Git object ID (40 or 64 hex) or `sha256:` image digest identifies the build, **not** a release label or floating tag. The operator supplies these IDs from a trusted deployment record. The tool checks their syntax and equality to the manifest, not what binary ran or will run.
2. Drain or pause, then stop the connector, reader, writer, worker, owner, diagnostics and all other processes accessing either tree. Disable restarts. `--stopped` is your confirmation, **not** a lock or shutdown command. No live, rolling or crash-recovery backup is supported.
3. Use dedicated, private local filesystems, with a trusted, exclusive parent for each output. Use the service account and `umask 077`. Keep inputs and destinations disjoint; avoid aliases such as bind mounts. Output paths must **not exist**, even as empty directories. Allow room for another full copy plus SQLite rebuild space. Validation needs a writable scratch parent beside the backup or `--scratch /private/existing-directory` elsewhere. Use encrypted storage suitable for raw conversations and withdrawn history, outside the checkout and image context.
4. If any SQLite `-wal`, `-shm` or `-journal` remains, stop. **Never delete sidecars** or copy only the main database. Preserve both complete cold trees with all companions first. Resolve shutdown/recovery separately on an isolated working copy with the matching old build, then retry on a cleanly closed copy. Unknown files, nested registries, extra spaces, symlinks, hard-linked files and special files also fail closed. Recognized files are settings, optional draft and content-addressed profiles, `asterkeep.db` and optional `learning.lock`, at root or in registered space directories. No environment file, external runtime profile, service secret or socket is collected separately.

## Backup and validate

Run from `apps/observatory` in the maintenance checkout, with its Python 3.13
`.venv` and `requirements.txt` installed. The private starter's `maintenance.md`
is a reference copy; `setup.sh` does not create a Python environment. Replace
the paths, create the private parent and scratch directories **only**, and set
`SOURCE_BUILD` from your independent inventory. Never substitute the maintenance
build for the actual source ID.

```sh
set -eu
umask 077
py=.venv/bin/python
source_build=${SOURCE_BUILD:?Set the recorded source commit or image ID}
src=/private/stopped
snapshot=/private/backups/notebook-001
"$py" -m observatory.maintenance backup --stopped --build "$source_build" \
  --config "$src/config" --data "$src/data" --output "$snapshot"
"$py" -m observatory.maintenance validate --stopped --build "$source_build" \
  --backup "$snapshot" --scratch /private/scratch
```

Record the printed `manifest_sha256` independently and compare it after transfer, validation and recovery. The manifest includes UTC creation time, source build, schema and an inventory of directories and SHA-256 file digests. The tool walks the actual filesystem, never extracts paths from a manifest, compares source and staged bytes and rechecks the source. Digests detect accidental changes, not a malicious replacement of both data and manifest. Use only trusted backups. The tool does not encrypt, authenticate, expire or erase copies. Apply the same privacy, withdrawal and destruction policy to backups, scratch space and failed copies.

## Restore, or upgrade once

Choose one action per output pair, in the same shell as above. For schema 22
use **restore** only. Rehearse rollback separately before any upgrade.

```sh
# Cold restore / rollback rehearsal, same schema and build as the source.
restored=/private/rehearsal/restored-001
"$py" -m observatory.maintenance restore --stopped --build "$source_build" \
  --backup "$snapshot" --output "$restored"
# Run the restored build's own verifier, not the maintenance checkout's
# verifier against an older notebook. Point this at that pinned app tree.
(cd /private/builds/source/apps/observatory && \
  OBSERVATORY_CONFIG="$restored/config" OBSERVATORY_DATA="$restored/data" \
  .venv/bin/python -m observatory.verify)
```

```sh
# Only for schema 20 or 21 predecessors. Set the independently
# recorded target commit or image digest, not a tag.
: "${TARGET_BUILD:?Set the pinned schema 22 build ID}"
next=/private/rehearsal/upgraded-001
"$py" -m observatory.maintenance upgrade --stopped --build "$source_build" \
  --backup "$snapshot" --target-build "$TARGET_BUILD" --output "$next"
OBSERVATORY_CONFIG="$next/config" OBSERVATORY_DATA="$next/data" \
  "$py" -m observatory.verify
```

The new root contains `config/`, `data/` and a `maintenance.json` receipt with build IDs, schemas, time, space count and manifest digest. Files are created privately (0600 under 0700 directories), not with original owners, ACLs or extended attributes. Check service UID, permissions and paths before any switch. No command starts services, contacts a model, grants access or changes deployment configuration.

For the private pilot, use the new root as `PILOT_ROOT` only after provisioning
fresh `keys/` and `sockets/` directories alongside `config/` and `data/` (all
four private, service-owned, 0700). Keep `maintenance.json` outside the mounts.
Do not rerun the starter's `setup.sh` on a restore. Recreate with optional
roles and model networks off; see the **Disable, stop and roll back** in `docs/pilot-deployment.md`
(`operator-guide.md` in the starter). For ordinary web Compose, point
`CONFIG_PATH` and `DATA_PATH` at the two subdirectories, not their parent.

Check the instance and diagnostic token, known job/revision, space count and IDs, linked accounts, aliases, holds, evidence and citations, pins, archive membership, model and embedding revision. Reconcile foundation edits and displacements, every correction, withdrawal and revocation since the snapshot before allowing reads or work. In isolation rehearse a synthetic correction and withdrawal on separate synthetic state. Verify the exact paired builds, destinations, role configuration and separate read/write grants. See the [notebook guide](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first). Only then deliberately repoint **both** mounts while stopped. Restore services selectively. Explicitly opt into capture per space only after fresh authorization.

## Failure and rollback

A nonzero exit is a stop signal. Do not bypass the check, edit `user_version`, manually merge database trees or reconnect a partial copy. The tool verifies and migrates private siblings named `.observatory-*` and renames the completed directory into place only after all checks succeed. A normal exception discards the entire stage, even after a successful per-database transaction. After interruption or power loss, secure any leftover staging directories and revalidate from the intact snapshot; this is not a filesystem crash-consistency guarantee. Never run competing maintenance or rename files during an operation.

On failed cutover, stop everything again, retain the failed tree separately and `restore` the untouched pre-upgrade backup to another new destination. Verify that copy with its matching build and repeat the access review before switching back. There is **no downgrade**, replay, conflict resolution or automatic recovery of writes made since the backup. The original stopped pair is also retained; its old capture flags may still be set.

## Compatibility and rehearsal evidence

The predecessor was checked from `git show cb9b380:apps/observatory/observatory/{storage,schema,search}.py` (each file separately). The tool checks SQLite's catalog, including triggers, implicit indexes and FTS shadow tables, against the pinned schema 20 and 21 fingerprints or a fresh schema 22 baseline. Different SQLite-generated DDL may fail closed. It checks SQLite integrity and foreign keys, FTS integrity, control rows, registry/steward and account correspondence, interpretation and card scope, vectors, searchable and archived membership, settings and profile revisions. Schemas 21 and 22 also use the app verifier for episode and hybrid journal lineage. Schema 22 checks foundation history as well. These checks cannot prove historical correctness, identity ownership, endpoint safety or embedding-service compatibility.

Schema 21 → 22 only adds empty foundation storage and guards. Schema 20 first goes through the verified schema 21 catalog; only `experiences` and `notebook` are rebuilt in this step. The migration preserves explicit receipt rowids (including gaps), event IDs, source and replacement links, hold/withdrawal states and immutable-receipt enforcement. It adds the expanded receipt states, empty exchange and episode-view structures and their protections. No historical dialogue is synthesized or reinterpreted. A legacy `episode:` event conflicts with the new reserved namespace: restore with schema 20 instead of relabeling evidence. Other versions, mixed trees and modified catalogs are unsupported, including older published scoring pilots.

Offline synthetic rehearsal used the actual predecessor Python modules to create two spaces, links, a corrected observation, interpretations, cards, pins, vectors and pending work. The precursor verified its own restored copy; the current build verified the upgraded copy and a subsequent withdrawal. Source and backup file digests stayed unchanged. The repeatable tests use a Git-free predecessor fixture checked against the same independent catalog fingerprint, exercise current cold restore and refuse corruption, spoofed versions, invalid paths and mid-migration failure:

```sh
# From apps/observatory
.venv/bin/python -m unittest discover -s tests -p 'test_maintenance.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_migrations.py' -v
```

This is a local synthetic rehearsal, not production, Docker-host, Unraid, power-loss or provider validation.
