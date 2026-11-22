#!/usr/bin/env bash
# Explicit packaging after Unity exports the Android Gradle project.
set -euo pipefail
: "${UNITY_EDITOR_PATH:?Installed Unity Editor required}"
workspace="$(pwd)"
project="$workspace/build/Android/Gradle"
android="$(dirname "$UNITY_EDITOR_PATH")/Data/PlaybackEngines/AndroidPlayer"
export JAVA_HOME="$android/OpenJDK" ANDROID_HOME="$android/SDK" ANDROID_SDK_ROOT="$android/SDK"
export GRADLE_USER_HOME="$workspace/work/gradle-home"
shopt -s nullglob
launchers=("$android"/Tools/gradle/lib/gradle-launcher-*.jar)
if [[ ! -f "$project/settings.gradle" || ${#launchers[@]} != 1 ]]; then
  echo '::error::Exported Gradle settings or exactly one embedded Gradle launcher is missing.'
  exit 1
fi
mkdir -p logs "$GRADLE_USER_HOME"
# Preserve Unity's Android properties and replace only our bounded settings.
python3 - "$project/gradle.properties" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
values = {
    'org.gradle.jvmargs': '-Xmx2048m -XX:MaxMetaspaceSize=512m -Dfile.encoding=UTF-8',
    'org.gradle.daemon': 'false',
    'org.gradle.parallel': 'false',
    'org.gradle.workers.max': '2',
    'systemProp.org.gradle.internal.http.connectionTimeout': '60000',
    'systemProp.org.gradle.internal.http.socketTimeout': '60000',
}
lines = p.read_text().splitlines() if p.exists() else []
lines = [s for s in lines if s.split('=', 1)[0].strip() not in values]
p.write_text('\n'.join(lines + [k + '=' + v for k, v in values.items()]) + '\n')
PY
printf '%s\n' 'RF MOBILE PHASE: Gradle assembleDebug (2 GiB heap, two workers, 30-minute timeout)'
status=0
packaging_pid=''
tail_pid=''
cleanup() {
  if [[ -n "$packaging_pid" ]]; then kill -TERM "$packaging_pid" 2>/dev/null || true; fi
  if [[ -n "$tail_pid" ]]; then kill "$tail_pid" 2>/dev/null || true; wait "$tail_pid" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 143' INT TERM
# The outer build monitor reports process CPU/RSS and log age even during quiet Gradle work.
# Do not enable --debug: verbose debug output can include credentials.
timeout --signal=TERM --kill-after=30s 30m \
  "$JAVA_HOME/bin/java" -Xmx2048m -XX:MaxMetaspaceSize=512m -Dfile.encoding=UTF-8 \
  -Dorg.gradle.internal.http.connectionTimeout=60000 -Dorg.gradle.internal.http.socketTimeout=60000 \
  -cp "${launchers[0]}" org.gradle.launcher.GradleMain \
  --no-daemon --stacktrace --info --console=plain --max-workers=2 \
  --project-dir "$project" assembleDebug > logs/gradle.log 2>&1 &
packaging_pid=$!
if [[ "${RF_PRIVATE_DIAGNOSTICS:-true}" == true ]]; then
  tail --pid="$packaging_pid" -n +1 -F logs/gradle.log &
  tail_pid=$!
fi
wait "$packaging_pid" || status=$?
packaging_pid=''
if [[ -n "$tail_pid" ]]; then wait "$tail_pid" || true; tail_pid=''; fi
if (( status != 0 )); then
  echo "::error::Gradle packaging exited with status $status (124 indicates the 30-minute timeout)."
  exit "$status"
fi
apk="$project/launcher/build/outputs/apk/debug/launcher-debug.apk"
test -s "$apk" || { echo '::error::Gradle succeeded but the expected debug APK is missing.'; exit 1; }
mkdir -p build/Android
cp "$apk" build/Android/Ravenfield_Mobile.apk
printf '%s\n' 'RF MOBILE PHASE: Gradle packaging complete; APK ready for ARM64 verification.'
