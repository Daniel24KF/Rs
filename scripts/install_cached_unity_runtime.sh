#!/usr/bin/env bash
# Restore the OS dependencies a binary-only Editor cache cannot contain.
# Matches unity-cli's Linux 2020.x prerequisites, including pinned legacy libssl.
set -euo pipefail
if [[ "${GITHUB_ACTIONS:-}" != true || "${RUNNER_OS:-}" != Linux ]]; then
  echo '::error::Unity host runtime installation is restricted to Linux Actions.'
  exit 1
fi
if [[ "$(dpkg --print-architecture)" != amd64 ]] || ! grep -qs '^ID=ubuntu$' /etc/os-release; then
  echo '::error::This cached Unity runtime recipe requires Ubuntu amd64.'
  exit 1
fi
# Jammy supplies legacy packages absent on newer Ubuntu; priority 100 prevents
# replacing the runner release's own packages (same policy as upstream unity-cli).
if [[ ! -f /etc/apt/sources.list.d/jammy.list ]]; then
  echo 'deb https://archive.ubuntu.com/ubuntu jammy main universe' | sudo tee /etc/apt/sources.list.d/jammy.list >/dev/null
fi
printf 'Package: *\nPin: release n=jammy\nPin-Priority: 100\n' | sudo tee /etc/apt/preferences.d/unity-cli-jammy >/dev/null
opts=(-o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 -o Acquire::Retries=2 -o DPkg::Lock::Timeout=120)
sudo timeout 180 apt-get "${opts[@]}" update -qq
sudo timeout 300 env DEBIAN_FRONTEND=noninteractive apt-get "${opts[@]}" install -y --no-install-recommends \
  xvfb libgtk2.0-0 libglu1-mesa libgconf-2-4 libncurses5 pulseaudio libxml2
: "${RUNNER_TEMP:?RUNNER_TEMP required}"
package="$(mktemp "$RUNNER_TEMP/rf-unity-libssl-XXXXXX.deb")"
trap 'rm -f -- "$package"' EXIT
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  --connect-timeout 15 --max-time 90 --retry 2 \
  'https://archive.ubuntu.com/ubuntu/pool/main/o/openssl/libssl1.1_1.1.0g-2ubuntu4_amd64.deb' -o "$package"
# Same SHA-256 pinned by RageAgainstThePixel/unity-cli's Unity 2020 installer.
printf '82e424d50e144320319414a1964d3a980abde4bc39fc7d8c2885819328cb5cb4  %s\n' "$package" | sha256sum --check --status
[[ "$(dpkg-deb -f "$package" Package)" == libssl1.1 ]]
[[ "$(dpkg-deb -f "$package" Architecture)" == amd64 ]]
sudo dpkg -i "$package"
sudo apt-get clean
echo '::notice::Restored Linux runtime libraries for the cached Unity 2020 Editor.'
