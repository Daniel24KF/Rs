#!/usr/bin/env bash
# Configuration check only; activation is performed by Buildalon on the host.
# Never print secret values or claim a license was acquired.
set -euo pipefail
if [[ -z "${UNITY_USERNAME:-}" ]]; then
  echo '::error::Set UNITY_USERNAME in repository Actions secrets to your Unity account email.'
  exit 1
fi
if [[ -z "${UNITY_PASSWORD:-}" ]]; then
  echo '::error::Set UNITY_PASSWORD in repository Actions secrets.'
  exit 1
fi
