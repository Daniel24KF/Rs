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
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python3 "$script_dir/configure_unity_android.py"
android="$(dirname "$UNITY_EDITOR_PATH")/Data/PlaybackEngines/AndroidPlayer"
export ANDROID_HOME="$android/SDK" ANDROID_SDK_ROOT="$android/SDK"
export ANDROID_NDK_ROOT="$android/NDK" JAVA_HOME="$android/OpenJDK"
# Stream both logs without a pipeline that could hide Unity's exit status.
: > "$log"
: > "$log.launcher.log"
unity_pid=''
tail_pid=''
monitor_pid=''
cleanup() {
  if [[ -n "$monitor_pid" ]]; then
    kill "$monitor_pid" 2>/dev/null || true
    wait "$monitor_pid" 2>/dev/null || true
  fi
  if [[ -n "$tail_pid" ]]; then
    kill "$tail_pid" 2>/dev/null || true
    wait "$tail_pid" 2>/dev/null || true
  fi
}
terminate() {
  if [[ -n "$unity_pid" ]]; then
    kill -TERM "$unity_pid" 2>/dev/null || true
    wait "$unity_pid" 2>/dev/null || true
  fi
  exit 143
}
trap cleanup EXIT
trap terminate INT TERM
python3 "$script_dir/monitor_build.py" --pid "$$" --log "$log" --log logs/gradle.log &
monitor_pid=$!
"$UNITY_EDITOR_PATH" -batchmode -quit -nographics -noaudio \
  -projectPath "$workspace/unity_project" \
  -buildTarget Android \
  -executeMethod RFMobile.Editor.MobileBuild.Build \
  -logFile "$log" > "$log.launcher.log" 2>&1 &
unity_pid=$!
if [[ "${RF_PRIVATE_DIAGNOSTICS:-true}" == true ]]; then
  tail --pid="$unity_pid" -n +1 -F "$log" "$log.launcher.log" &
  tail_pid=$!
else
  echo 'Unity is running; recovered game logs are suppressed in public Actions.'
fi
status=0
wait "$unity_pid" || status=$?
unity_pid=''
# GNU tail drains the final lines and exits when Unity is gone.
if [[ -n "$tail_pid" ]]; then wait "$tail_pid" || true; fi
tail_pid=''
if (( status != 0 )); then
  python3 scripts/report_unity_failure.py "$log" || true
  if [[ -s "$log.launcher.log" ]]; then
    python3 scripts/report_unity_failure.py "$log.launcher.log" || true
  fi
fi
if (( status == 0 )) && [[ "${RF_EXPORT_GRADLE:-false}" == true ]]; then
  bash "$script_dir/package_android.sh" || status=$?
  if (( status != 0 )) && [[ -s logs/gradle.log ]]; then
    python3 "$script_dir/report_unity_failure.py" logs/gradle.log || true
  fi
fi
exit "$status"
