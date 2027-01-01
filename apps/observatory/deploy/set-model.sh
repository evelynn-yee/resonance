#!/usr/bin/env bash
# Run on the host with the service stopped. No credential in arguments or env.
set +x
set -euo pipefail
umask 077
export LC_ALL=C
if [[ $# != 3 || $1 != /* || ! -d $1 || -L $1 ]]; then
  echo 'Usage: bash set-model.sh /absolute/path/to/keys AREA provider/model' >&2; exit 2
fi
folder=$1; area=$2; route=$3
case "$area" in
  embedding|interpretation|classification|salience|fit_review|organization|reflection|evidence_review|consolidation|authored_comparison) ;;
  *) echo 'Unknown model area' >&2; exit 2 ;;
esac
[[ $route =~ ^(llama|openai)/[a-zA-Z0-9_][a-zA-Z0-9_./:+-]{0,179}$ && $route != *//* && $route != */ ]] || {
  echo 'Expected llama/model or openai/model' >&2; exit 2; }
owner=$(stat -c %u -- "$folder"); group=$(stat -c %g -- "$folder")
[[ $(stat -c %a -- "$folder") == 700 && ( $EUID == 0 || $EUID == "$owner" ) ]] || {
  echo 'Use a private service-owned directory and run as the owner or administrator' >&2; exit 1; }
target="$folder/model-$area"
[[ ! -L $target && ( ! -e $target || -f $target ) ]] || exit 1
unset secret
IFS= read -r -s -p "New API key for $area ($route): " secret || exit 1
printf '\n' >&2
[[ $secret =~ ^[!-~]{1,512}$ ]] || { echo 'Enter one nonempty printable ASCII token' >&2; exit 1; }
tmp=$(mktemp -- "$folder/.binding.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
printf '%s\n%s\n' "$route" "$secret" > "$tmp"
unset secret
if (( EUID == 0 )); then chown "$owner:$group" "$tmp"; fi
chmod 600 "$tmp"
mv -fT -- "$tmp" "$target"
trap - EXIT
printf 'Saved %s (%s). Recreate the worker to apply.\n' "$area" "$route"
