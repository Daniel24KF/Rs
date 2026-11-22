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
# Preserve Unity's status while surfacing bounded private diagnostics on failure.
status=0
"$UNITY_EDITOR_PATH" -batchmode -quit -nographics -noaudio \
  -projectPath "$workspace/unity_project" \
  -buildTarget Android \
  -executeMethod RFMobile.Editor.MobileBuild.Build \
  -logFile "$log" > "$log.launcher.log" 2>&1 || status=$?
if (( status != 0 )); then
  python3 scripts/report_unity_failure.py "$log" || true
  if [[ -s "$log.launcher.log" ]]; then
    python3 scripts/report_unity_failure.py "$log.launcher.log" || true
  fi
fi
exit "$status"
