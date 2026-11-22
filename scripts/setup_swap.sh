#!/usr/bin/env bash
# Only run on the Actions Linux host, never in the Arena container.
set -euo pipefail
if [[ "${GITHUB_ACTIONS:-}" != true || "${RUNNER_OS:-}" != Linux ]]; then
  echo '::error::Swap setup is restricted to the Linux Actions runner.'
  exit 1
fi
: "${RUNNER_TEMP:?RUNNER_TEMP must identify the runner temporary directory}"
size_gib="${RF_SWAP_SIZE_GIB:-16}"
case "$size_gib" in
  4|16) ;;
  *) echo '::error::Only the 16 GiB export or 4 GiB build swap profiles are supported.'; exit 1 ;;
esac
size_bytes=$((size_gib * 1024 * 1024 * 1024))
# Prefer a separately mounted /mnt when it has enough space. Otherwise account
# explicitly for the file on the runner's normal temporary filesystem.
free_bytes() { df -PB1 "$1" | awk 'NR == 2 {print $4}'; }
swap_dir="$RUNNER_TEMP"
if mountpoint -q /mnt && (( $(free_bytes /mnt) >= size_bytes + 2 * 1024**3 )); then
  swap_dir=/mnt
fi
if (( $(free_bytes "$swap_dir") < size_bytes + 2 * 1024**3 )); then
  echo "::error::Not enough space for a ${size_gib} GiB swap file plus 2 GiB reserve. Use a runner with more storage."
  exit 1
fi
swap_file="$swap_dir/rf-mobile-build.swap"
if [[ -e "$swap_file" || -L "$swap_file" ]]; then
  echo '::error::Workflow swap path already exists; refusing to overwrite it.'
  exit 1
fi
created=false
cleanup_failure() {
  if [[ "$created" == true ]]; then
    if sudo swapoff "$swap_file"; then
      sudo rm -f -- "$swap_file"
    elif ! swapon --show=NAME --noheadings | grep -Fxq "$swap_file"; then
      sudo rm -f -- "$swap_file"
    fi
  fi
}
trap cleanup_failure ERR
created=true
# Restrict permissions at creation time, including when fallocate needs dd fallback.
sudo install -m 600 /dev/null "$swap_file"
if ! sudo fallocate -l "$size_bytes" "$swap_file"; then
  sudo dd if=/dev/zero of="$swap_file" bs=1M count=$((size_gib * 1024)) status=progress
fi
sudo mkswap "$swap_file"
sudo swapon "$swap_file"
# Record ownership immediately so the final always() cleanup can find this file.
printf 'swap_file=%s\n' "$swap_file" >> "${GITHUB_OUTPUT:?GITHUB_OUTPUT must be available}"
sudo sysctl vm.swappiness=60
swapon --show --bytes
free -h
df -h . "$swap_dir"
remaining=$(free_bytes .)
echo "::notice::Provisioned ${size_gib} GiB swap; workspace free disk after allocation is $((remaining / 1024**3)) GiB. The 28 GiB preflight is measured before allocating swap."
if (( remaining < 28 * 1024**3 )); then
  echo '::warning::Swap consumes runner storage: less than 28 GiB remains for Unity and extraction. This is an opt-in constrained-runner attempt; disk exhaustion is still possible.'
fi
trap - ERR
