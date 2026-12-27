# Privacy and security

Use invented, authorized material only. A synthetic flag does not detect real
text. Never paste a conversation, credential, diary entry or personal identifier
into these pilots. Keep databases, export archives, model files, access tokens
and working profiles outside version control, even if ignored.

- Leave ports on loopback. Use authenticated TLS or an SSH tunnel for remote access.
  Basic authentication alone does not protect traffic. Protect .env files and backups.
- Review endpoints and request bodies before switching away from scripted mode.
  A local server can still forward data elsewhere. Don't enable external providers
  unless authorized to send the material and incur any cost.
- Pair only trusted workers. Review the source of any weights or adapter.
  Never mount the Docker socket into an application container.
- Stop services before copying state. Preserve matching code and data for rollback.
  Treat exported bundles and derived adapters as separate copies when withdrawing data.

Report suspected issues privately to the repository owner, with the application,
revision and a synthetic reproduction. Never include live logs, rendered Compose
output or a real dataset. If a credential leaked, revoke it first.
