# Private source-only migration preparation

## Current limits

This working tree is prepared for private `rajaDevs/rs2` as well as the original `Daniel24KF/Rs`. The current Arena session cannot create an orphan branch, push to another branch/repository's `main`, or switch branches. A source-only ZIP is an alternative handoff, not a Git commit or a completed migration. Import it into a freshly initialized repository to avoid carrying old Git history. Do not upload the existing `.git` directory.

The configured GitHub connection could not resolve the new private repository. Grant the Arena GitHub connection access before asking it to inspect or dispatch workflows there. Revoke any access token pasted into chat. Never put tokens into a remote URL, shell history, tracked files or workflow inputs.

## Secrets

- `GAME_ARCHIVE_URL`: private HTTPS input archive URL. The workflow prefers this secret over the optional dispatch input. No real game download URL is supplied in the source snapshot. Do not put a sensitive URL into the dispatch input, which is not secret storage.
- `UNITY_USERNAME` and `UNITY_PASSWORD`: used by Buildalon's host Unity Personal activation and license return. `UNITY_LICENSE` is not read by this recipe.

The manual **Request legacy Unity activation file** workflow can create an **`.alf` activation request**, not a usable `.ulf` license. Whether Unity allows manual conversion depends on the account/license/version. Do not assume the legacy path supports Personal accounts or guarantees a license. The host APK workflow does not need this ALF workflow.

## Android build diagnostics and bounds

- Unity performs Android ARM64 IL2CPP project export; the explicit Gradle phase then invokes the installed Unity Gradle launcher with `--no-daemon --stacktrace --info --console=plain --max-workers=2` and `assembleDebug`.
- Gradle has a 2 GiB Java heap, 512 MiB metaspace limit, two workers, parallel execution disabled, 60-second HTTP connect/read timeouts, and a 30-minute process timeout with a subsequent kill bound. `--no-daemon` disables persistent reuse; Gradle may still spawn a single-use JVM when required to honor JVM settings.
- The outer build step remains bounded to 120 minutes; the job to 180 minutes. Export plus packaging must fit inside the same build-step limit.
- A 60-second heartbeat reports descendant process names (not arguments/environment), cumulative CPU seconds, resident memory, free swap/available RAM, and Unity/Gradle log age/size. Heartbeats prove monitor liveness, not that a particular build phase is making useful progress.
- Unity and Gradle logs stream in private runs. Unity emits phase markers around texture overrides and BuildPipeline export. Unchanged ASTC texture settings and already-disabled native plugins avoid unnecessary `SaveAndReimport` calls.
- No unsupported IL2CPP flags or fabricated memory guarantees were added. Run #28 timed out; its final logs remain unavailable in this environment, so a Gradle/network hang or an IL2CPP memory bottleneck has **not been established or fixed by evidence**. No successful APK is claimed.
- ARM64 IL2CPP contents are verified before private APK upload. An export directory or a successful shell stub is not an APK build.

## Privacy and caching

Keep the target repository private. Game-derived `unity_project/Library` and APK/diagnostic artifact storage are disabled for public runs. The legacy activation/inspection utility remains private-only. Do not migrate old caches/artifacts/history blindly: source-only ZIP import does not move them to a new repository. The new repository will start cold unless a separately authorized and appropriately private transfer is arranged.

The source ZIP excludes `.git`, `PUBLICATION_AUDIT.md`, caches, recovered projects, logs, credentials, archives and build outputs. Tests include explicit synthetic data and example URLs, not real game archives or account credentials. No scanner or source ZIP can guarantee absence of all conceivable encoded secrets or confer redistribution rights.
