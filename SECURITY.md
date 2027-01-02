# Privacy and security

Local experiments may use your own observations, conversations and records
that you have permission to process. Select the correct data type. Labels
record origin, not permission, and no app can identify personal text reliably.
Use a separate data directory outside the checkout and container build context.
Never enter credentials as examples. Check where configured models and workers run.

Use invented material for public examples, tests, screenshots and reproductions.
Review the staged diff, build contents and release assets before publication.
Keep identifiers, transcripts, local policies, logs, databases, exports, trained
weights, access tokens and model bindings out of uploads, even when ignored.

- Leave ports on loopback. Use authenticated TLS or an SSH tunnel for remote access.
  Basic authentication alone does not protect traffic. Protect .env files and backups.
- Review endpoints and request bodies before enabling model calls.
  A local server can still forward data elsewhere. Don't enable external providers
  unless authorized to send the material and incur any cost. Observatory’s
  default Compose service does not start the notebook worker or connector
  sockets. Before enabling those roles, review storage, capture, recall and
  model destinations separately. Direct OpenAI processing requires explicit
  approval; sending live cues to an embedder is a separate decision. See the
  [private pilot guide](docs/pilot-deployment.md).
- Pair only trusted workers. Review the source of any weights or adapter.
  Never mount the Docker socket into an application container.
- Stop services before copying state. Preserve matching code and data for rollback.
  Observatory requires [same-build cold recovery](docs/notebook-maintenance.md).
  Withdrawing a source in Distillery does not notify Forge. Withdraw matching
  bundles there too and account for downloaded ZIPs, worker checkpoints,
  adapters and backups. Invalidation does not erase those copies.

Report suspected issues privately to the repository owner, with the application,
revision and a synthetic reproduction. Never include live logs, rendered Compose
output or a real dataset. If a credential leaked, revoke it first.
