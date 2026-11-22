#!/usr/bin/env bash
# Validate configuration only. Never print secret values or claim a license was acquired.
set -euo pipefail
if [[ -z "${UNITY_EMAIL:-}" ]]; then
  echo '::error::Set UNITY_USERNAME in repository Actions secrets to your Unity account email.'
  exit 1
fi
if [[ -z "${UNITY_PASSWORD:-}" ]]; then
  echo '::error::Set UNITY_PASSWORD in repository Actions secrets.'
  exit 1
fi
if [[ -z "${UNITY_LICENSING_SERVER:-}" ]]; then
  echo '::error::Set UNITY_LICENSING_SERVER to an actual reachable Unity licensing server address. Username/password alone do not configure a licensing server or provide an Editor license. See README.'
  exit 1
fi
