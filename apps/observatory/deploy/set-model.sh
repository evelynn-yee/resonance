#!/usr/bin/env bash
# Run on the host with the service stopped. No credential in arguments or env.
set +x
set -euo pipefail
umask 077
export LC_ALL=C
if [[ $# -lt 3 || $1 != /* || ! -d $1 || -L $1 ]]; then
  echo 'Usage: bash set-model.sh /absolute/path/to/keys AREA provider/model [name=value ...]' >&2; exit 2
fi
folder=$1; area=$2; route=$3
case "$area" in
  embedding|interpretation|classification|salience|fit_review|organization|reflection|evidence_review|consolidation|authored_comparison) ;;
  *) echo 'Unknown model area' >&2; exit 2 ;;
esac
[[ $route =~ ^(llama|openai)/[a-zA-Z0-9_][a-zA-Z0-9_./:+-]{0,179}$ && $route != *//* && $route != */ ]] || {
  echo 'Expected llama/model or openai/model' >&2; exit 2; }
# Only nonsecret, typed settings in argv. Do not accept JSON fragments, shell
# expressions, or a destination read back from the binding itself.
invalid() { echo 'Invalid, unsupported or duplicate model option' >&2; exit 2; }
integer() { [[ $value =~ ^(0|[1-9][0-9]{0,9})$ ]] && (( value >= $1 && value <= $2 )) || invalid; }
number() {
  [[ $value =~ ^(0|[1-9][0-9]{0,2})(\.[0-9]{1,6})?$ ]] || invalid
  awk -v n="$value" -v low="$1" -v high="$2" 'BEGIN {exit !(n>=low && n<=high)}' || invalid
}
shift 3
declare -A seen=()
options=''; context=16384; tokens=1024
if [[ $route == openai/* ]]; then tokens=2048; fi
for option in "$@"; do
  [[ $option =~ ^([a-z_]+)=(.+)$ ]] || invalid
  name=${BASH_REMATCH[1]}; value=${BASH_REMATCH[2]}
  [[ ! ${seen[$name]+yes} ]] || invalid
  seen[$name]=1
  if [[ $area == embedding && $name != context && $name != timeout && $name != origin ]]; then invalid; fi
  case "$name" in
    context) integer 512 131072; context=$value ;;
    tokens) integer 16 32768; tokens=$value ;;
    timeout) number 0.1 180 ;;
    temperature) number 0 2 ;;
    top_p) number 0.000001 1 ;;
    top_k) [[ $route == llama/* ]] || invalid; integer 0 1000 ;;
    seed) [[ $route == llama/* ]] || invalid; integer 0 2147483647 ;;
    reasoning_effort)
      [[ $route == openai/* && $value =~ ^(none|minimal|low|medium|high|xhigh)$ ]] || invalid
      value="\"$value\"" ;;
    revision) [[ $value =~ ^[A-Za-z0-9_.:-]{1,80}$ ]] || invalid; value="\"$value\"" ;;
    origin)
      [[ $route == llama/* && $value =~ ^https?://([a-z0-9.-]+)(:([1-9][0-9]{0,4}))?$ ]] || invalid
      host=${BASH_REMATCH[1]}; port=${BASH_REMATCH[3]:-80}
      [[ $host != api.openai.com && $host != *. && ${#host} -le 253 && $port -le 65535 ]] || invalid
      IFS=. read -r -a labels <<< "$host"
      for label in "${labels[@]}"; do
        [[ $label =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ ]] || invalid
        if [[ $host =~ ^[0-9.]+$ ]]; then
          [[ ${#labels[@]} == 4 && $label =~ ^(0|[1-9][0-9]{0,2})$ && $label -le 255 ]] || invalid
        fi
      done
      pin=$(printf %s "$value" | sha256sum)
      name=origin_sha256; value="\"${pin%% *}\"" ;;
    *) invalid ;;
  esac
  options+="${options:+,}\"$name\":$value"
done
[[ $area == embedding ]] || (( tokens + 256 < context )) || invalid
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
if [[ -n $options ]]; then printf '{%s}\n' "$options" >> "$tmp"; fi
if (( EUID == 0 )); then chown "$owner:$group" "$tmp"; fi
chmod 600 "$tmp"
mv -fT -- "$tmp" "$target"
trap - EXIT
printf 'Saved %s (%s). Recreate affected services to apply.\n' "$area" "$route"
