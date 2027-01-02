#!/usr/bin/env bash
# Initialize a disposable, fresh Unraid installation. Never source an env file.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [[ $# != 3 || ! $1 =~ ^/mnt/[a-zA-Z0-9_-]+$ || ! $2 =~ ^[1-9][0-9]{0,8}$ || ! $3 =~ ^[1-9][0-9]{0,8}$ ]]; then
  echo 'Usage: bash setup.sh /mnt/POOL DEDICATED_UID DEDICATED_GID' >&2; exit 2
fi
pool=$1; uid=$2; gid=$3
[[ $pool != /mnt/user && $pool != /mnt/user0 && ! -L $pool ]] && mountpoint -q "$pool" || {
  echo 'Expected a direct, mounted local pool, not a user share.' >&2; exit 1; }
[[ $uid != 99 && $gid != 100 && ( $EUID == 0 || ( $EUID == "$uid" && $(id -g) == "$gid" ) ) ]] || {
  echo 'Use a dedicated, non-shared service identity; run as its owner or an administrator.' >&2; exit 1; }
root="$pool/observatory-test-a"
[[ ! -e .env && ! -L .env && ! -e $root && ! -L $root ]] || {
  echo 'Existing .env or test path. Refusing to overwrite or rotate anything.' >&2; exit 1; }
command -v openssl >/dev/null
[[ -f pilot.env.example ]]
[[ -f REVISION && ! -L REVISION && ! -L pilot.env.example ]]
revision=$(<REVISION)
[[ $revision =~ ^[a-f0-9]{64}$ && $(grep '^PILOT_REVISION=' pilot.env.example) == "PILOT_REVISION=$revision" ]] || {
  echo 'Mismatched or missing build revision. Use the complete matching ZIP.' >&2; exit 1; }
mkdir -m 700 -- "$root"
mkdir -m 700 -- "$root"/{config,data,keys,sockets}
for role in web reader writer; do
  openssl rand -hex 32 > "$root/keys/$role"
  chmod 600 "$root/keys/$role"
done
if (( EUID == 0 )); then
  chown "$uid:$gid" "$root"/keys/{web,reader,writer} "$root"/{config,data,keys,sockets} "$root"
fi
set -C
sed -e "s|^PILOT_ROOT=.*|PILOT_ROOT=$root|" -e "s/^PILOT_UID=.*/PILOT_UID=$uid/" \
    -e "s/^PILOT_GID=.*/PILOT_GID=$gid/" -e 's/^PILOT_INSTANCE=.*/PILOT_INSTANCE=unraid-test-a/' \
    pilot.env.example > .env
printf 'Created %s and .env. No services started. Keep keys/web private.\n' "$root"
