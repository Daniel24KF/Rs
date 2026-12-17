#!/usr/bin/env bash
# Configuration check only; activation is performed by Buildalon on the host.
# Never print secret values or claim a license was acquired.
set -euo pipefail
if [[ -n "${UNITY_LICENSE:-}" ]]; then
  echo '::notice::A Unity license-file secret is configured; activation will use it first.'
  exit 0
fi
if [[ -z "${UNITY_EMAIL:-${UNITY_USERNAME:-}}" || -z "${UNITY_PASSWORD:-}" ]]; then
  echo '::error::Set UNITY_LICENSE (a valid Unity .ulf license file) or UNITY_EMAIL (or UNITY_USERNAME) together with UNITY_PASSWORD in repository Actions secrets.'
  exit 1
fi
