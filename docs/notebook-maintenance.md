# Observatory · cold notebook maintenance

Use the **same schema 22 build** for backup, validation, restore and startup.
These offline commands handle both mounts, including the registry and every
observer space. They do not upgrade a notebook, start services or call models.
For a first installation, start with separate, empty config and data directories.
The schema number alone is insufficient: startup also checks the SQLite catalog.

| Command | Input | Result |
| --- | --- | --- |
| `backup` | Stopped config and data mounts, recorded build ID | Private copy and `manifest.json` |
| `validate` | Snapshot and recorded build ID | Checks a disposable copy; no permanent output |
| `restore` | Validated snapshot and identical build ID | New `config/` and `data/` pair with capture off |

**Never run the app on the snapshot.** The snapshot retains the original
control flags. Restore disables human and episode capture and changes control
generations. Recall visibility, pauses, pending reports, links
and compaction policy can survive. An old permission is not new consent.
Keep the worker, connector and network access off until you have reconciled
corrections, withdrawals and permissions. Validation cannot prove that every
historical decision was correct. Reindexing a changed embedding space is a
separate model operation, not part of recovery.

Restoring also clears queued dream and rebuild requests. Review pending intake
and the schedule before enabling a worker on the restored copy.

## Before copying

1. Inventory the running build, worker, connector, deployment settings,
   credentials, model revisions and mounts privately outside the snapshot.
   Use a full lowercase Git commit (40 or 64 hex) or `sha256:` image digest,
   **not** a release label or floating tag. The tool checks syntax and equality
   to the manifest, not what binary ran or will run.
2. Stop the connector, reader, writer, worker, owner web service and all other
   processes accessing either tree. Disable restarts. `--stopped` is your
   confirmation, **not** a lock or shutdown command. No live, rolling or
   crash-recovery backup is supported.
3. Use encrypted, private local storage outside the checkout and image context.
   Use the service account and `umask 077`. Keep inputs and destinations
   disjoint; avoid aliases such as bind mounts. Each output needs a trusted,
   exclusive parent. Output paths must **not exist**, even as empty directories.
   Allow room for another full copy and SQLite scratch space. Validation needs
   a writable parent beside the backup or `--scratch /private/existing-directory`
   elsewhere.
4. If any SQLite `-wal`, `-shm` or `-journal` remains, stop. **Never delete
   sidecars** or copy just the main database. Preserve both complete trees
   with their companions first. Resolve shutdown or recovery separately on an
   isolated working copy with the matching build, then retry after clean
   closure. Do not add files to the mounts or follow symlinks. Environment
   files, service secrets, model bindings and sockets belong outside the pair.

## Backup and validate

Run from `apps/observatory` in the matching source checkout, with its Python 3.13
`.venv` and `requirements.txt` installed. The private starter's `maintenance.md`
is a reference copy; `setup.sh` does not create a Python environment. Replace
the paths, create the private parent and scratch directories **only**, and set
`SOURCE_BUILD` from your independent inventory. Stop if the source build cannot be identified.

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

Record `manifest_sha256` independently and compare it after transfer, validation
and recovery. The manifest includes UTC creation time, source build, schema and
an inventory of directories and SHA-256 file digests. The tool walks the actual
filesystem, compares source and staged bytes, then rechecks the source. Digests
detect accidental changes, not malicious replacement of both data and manifest.
Use only trusted backups. The tool does not encrypt, authenticate, expire or
erase copies. Apply the same privacy, withdrawal and destruction policy to
backups, scratch space and failed copies.

## Restore into new directories

In the same shell, use an unused destination. Run the matching verifier on
that restored pair, not on the original mounts or the snapshot.

```sh
restored=/private/rehearsal/restored-001
"$py" -m observatory.maintenance restore --stopped --build "$source_build" \
  --backup "$snapshot" --output "$restored"
OBSERVATORY_CONFIG="$restored/config" OBSERVATORY_DATA="$restored/data" \
  "$py" -m observatory.verify
```

The new root contains `config/`, `data/` and a `maintenance.json` receipt with
the build, time, schema, space count and manifest digest. Files are created
privately (0600 under 0700 directories), not with original owners, ACLs or
extended attributes. Check service UID, permissions and paths before switching.

For the private pilot, use the new root as `PILOT_ROOT` only after provisioning
fresh `keys/` and `sockets/` directories alongside `config/` and `data/` (all
four private, service-owned, 0700). Provision a fresh owner password in
`keys/web` before starting. Keep `maintenance.json` outside the mounts.
Do not rerun the starter's `setup.sh` on a restore. Recreate with optional
roles and model networks off; see **Disable, stop and roll back** in `docs/pilot-deployment.md`
(`operator-guide.md` in the starter). For ordinary web Compose, point
`CONFIG_PATH` and `DATA_PATH` at the two subdirectories, not their parent.

## Check before reconnecting

1. Compare the manifest digest to your independent record. Check service
   ownership, space IDs, contacts, aliases, exact account links and a known
   receipt. Inspect holds, citations, archived interpretations, pins, owner
   adjustments and the configured embedding revision.
2. Reconcile **every change since the snapshot**, especially withdrawn text,
   corrections and revoked permissions. Keep the copy isolated if anything
   expected to be retired is still visible. Use separate invented data to
   rehearse a correction and withdrawal, not the recovery copy.
3. With all services stopped, switch **both** mounts. Start the owner web
   service only. Check the [notebook](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first),
   pending work and retained permissions again. Verify worker routes and
   read/write credentials separately. Enable each role deliberately; enable
   capture last, per space, only after fresh authorization.

## Failure and rollback

A nonzero exit is a stop signal. Do not edit schema numbers, merge trees,
reconnect a partial copy or rename files during maintenance. Secure leftover
staging directories after interruption and revalidate the untouched snapshot.
On a failed switch, stop everything, preserve the failed pair separately and
restore the verified snapshot to another new destination. Repeat verification
and the access review with the same build. Later writes are not replayed, and
the original stopped pair may still have capture enabled.
