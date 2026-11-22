#!/usr/bin/env bash
# Run only on the licensed host runner; no Docker or credential arguments.
set -euo pipefail
: "${UNITY_EDITOR_PATH:?UNITY_EDITOR_PATH must point to the installed Unity Editor}"
if [[ ! -x "$UNITY_EDITOR_PATH" ]]; then
  echo '::error::UNITY_EDITOR_PATH is not executable.'
  exit 1
fi
workspace="$(pwd)"
log="${1:-logs/unity-first.log}"
if [[ "$log" != /* ]]; then log="$workspace/$log"; fi
mkdir -p "$(dirname "$log")"
# exec preserves Unity's failure status for the workflow's bounded repair/retry.
exec "$UNITY_EDITOR_PATH" -batchmode -quit -nographics \
  -projectPath "$workspace/unity_project" \
  -buildTarget Android \
  -executeMethod RFMobile.Editor.MobileBuild.Build \
  -logFile "$log"
