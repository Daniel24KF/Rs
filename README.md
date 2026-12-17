# Ravenfield Mobile — public interoperability build scaffold

**Status:** scripts and workflow definitions prepared and locally tested. No game archive was downloaded to Arena, no Unity build has run, and no APK has been produced. This is an experimental porting scaffold, not a verified automatic Ravenfield-to-Android converter.

## Repository and deployment

The workflows are configured for the existing **public `Daniel24KF/Rs` repository** and restricted to that exact owner/repository identity. Public visibility is intentional; do not place credentials, proprietary game files, private logs, or sensitive activation requests in public artifacts or workflow inputs. No separate repository needs to be created.

The archive-retrieval update is based on `Rs` main at `9fba644` and developed on `arena/b369e363-rs`. The build runs directly on the Ubuntu host using Buildalon to install and activate Unity Personal. Configure the two account secrets and runner prerequisites below. Pushing or merging these files does not automatically trigger a build; both workflows are manual-only.

## What is included

```
.github/workflows/build-apk.yml
.github/workflows/request-activation.yml
scripts/check_unity_license.sh
scripts/check_runner_resources.py
scripts/setup_swap.sh
scripts/cleanup_export_inputs.py
scripts/build_android.sh
scripts/export_project.py
scripts/patch_project.py
scripts/fix_compiler_errors.py
scripts/validate_archive.py
scripts/download_archive.py
templates/Mobile/*.cs
templates/Editor/MobileBuild.cs
tests/test_pipeline.py
tests/test_resources.py
tests/test_constrained_runner.py
tests/test_download_archive.py
```

- A manual build workflow restricted to this repository; **no push or pull-request triggers**.
- Runner-only HTTPS `curl -L` retrieval with a temporary cookie jar, optional known SHA-256 verification, ZIP/path-safety validation and `7z` extraction. Archive validation/extraction now precedes Unity installation and Personal activation; invalid inputs fail without acquiring a license seat.
- AssetRipper **1.1.7**, using its actual `AssetRipper_linux_x64.zip` release and verified localhost form endpoints. There is no invented `-i`/`-o` CLI, `.tar.xz` filename, or unverified animation-skip flag. Original animation clips are retained; export/animation failures stop the build with diagnostics rather than deleting animation data. The release digest is checked when GitHub supplies one.
- A conservative patcher preserving recovered `.meta` GUIDs. Steamworks source and SteamManager are excluded on Android, common Steam desktop APIs get a bounded no-op shim, and Steam plugin import metadata is disabled. It reports Steam as unavailable, never as authenticated or entitled. Unknown signatures remain compiler errors. It does **not** modify ownership checks to claim success.
- Local mod discovery adapters for literal RFC/RFL filesystem scans in `ModManager`. Unrecognized discovery implementations are reported for manual integration. Existing deserialization remains the game's responsibility.
- File/memory AssetBundle loader hooks (sync and async) and scene material fallback passes. Unsupported/custom PC shaders are approximated with `Standard` or `Mobile/Diffuse`, with basic color/texture preservation.
- A 1920×1080 scale-with-screen-size touch Canvas, safe-area anchors, independent pointer ownership and four context panels: infantry, ground vehicles, helicopters and fixed-wing aircraft. `SteelInput.GetAxis/GetButton/GetButtonDown/GetButtonUp` call sites are bridged where recognized; unrecognized aliases/overloads need inspection. The original input class is not recursively rewritten.
- Host-runner Unity setup with `buildalon/unity-setup@v3` (2020.3.49f1, Android SDK/NDK and OpenJDK), Ubuntu shared libraries, and Personal activation through `buildalon/activate-unity-license@v3`. Only the username and password secrets are used; the action's post hook is configured with `return-license: always`.
- A version-specific Unity Editor build method: Android ARM64 only, IL2CPP, Vulkan first/GLES3 fallback, multithreaded rendering, ASTC 6×6 overrides, APK output (not AAB), and fallback shader retention. `scripts/build_android.sh` invokes the installed `"$UNITY_EDITOR_PATH" -batchmode -quit -nographics` with the Android target and `RFMobile.Editor.MobileBuild.Build` method. The first attempt and bounded retry share this helper; neither uses Docker or GameCI Builder.
- One bounded compiler-error repair/retry: qualify known ambiguous `UnityEngine.Object` static calls. It does **not** erase methods, invent missing APIs, add arbitrary `dynamic` stubs, or hide unresolved errors.
- APK existence/ARM64 IL2CPP checks, SHA-256, and GitHub Actions artifacts (treat them as accessible to repository viewers) with three-day retention. No Releases, Pages, external Filebin upload, extracted-asset commit, or public mirror.

## Device profiles (targets, not performance guarantees)

| Setting | Adreno 750 / Snapdragon 8 Gen 3 | Mali-G57 / Helio G99 and unknown devices |
|---|---:|---:|
| Bot limit requested through game adapter | 56 | 24 |
| Fixed timestep | 0.025 s | 0.033 s |
| Target frame rate | 60 | 45 |
| Resolution | Dynamic scale 0.85–1.0 where driver supports it | Fixed 75% framebuffer dimensions |
| Far clip | Recovered value | At most 450 m |
| Shadow distance | 70 m | 25 m |

GPU detection accepts Adreno strings containing `750` (including `Adreno (TM) 750`), plus SM8650/Snapdragon device identifiers. Conservative settings apply to Mali-G57 and all unknown hardware. CPU/GPU names on Android are not standardized.

**Bot integration is not verified.** The reflection bridge probes `GameManager.GameParameters().actorCount` when it is a mutable reference object. If that path is unavailable, it warns and does not pretend a spawn cap was applied. Wire `MobileGameBridge.BotLimitOverride` to the inspected pre-match configuration/spawn code. An already-running match is not retroactively despawned. Likewise, the vehicle bridge probes `FpsActorController.instance.actor.seat.vehicle`; adapt `ContextOverride` and input bind names to the recovered version. Reflection entry points may require additional `link.xml` entries if the recovered assembly is not `Assembly-CSharp`.

## Before running

1. **Repository is intentionally public.** Workflows permit this public repository but remain restricted to `Daniel24KF/Rs`. Actions logs and artifacts may be visible to repository viewers: never upload proprietary inputs, credentials, licenses, or sensitive reports. Restrict artifact contents and retention, and do not use the legacy activation workflow on a public repository.
2. **Constrained-runner attempt.** Defaults now permit **7 GiB physical RAM / 28 GiB free disk before swap allocation and installation**. The first action frees disk while preserving Android and the tool cache (`android: false`, `tool-cache: false`, `swap-storage: true`); that action removes old swap, it does not create new swap. After preflight, `scripts/setup_swap.sh` explicitly provisions **16 GiB swap**, restricts the file to mode 600, activates it, and runs `swapon --show --bytes`, `free -h` and `df -h`. It prefers a separately mounted `/mnt` with capacity, otherwise uses the runner temporary filesystem. Private Actions minutes/storage may be billed; no larger runner is automatically purchased.
3. **Provide an authorized, trusted ZIP or RAR archive.** Set the direct HTTPS archive URL as the `RAVENFIELD_ARCHIVE_URL` Actions secret (not a workflow input, to avoid exposing signed links in public run metadata), and optionally enter the archive's known SHA-256 (strongly recommended). Hosted-file landing pages are not accepted as direct archive inputs. RAR validation requires 7-Zip; both formats are checked for unsafe paths, links and expanded size before extraction. Never build unknown/untrusted recovered code while supplying Unity licensing credentials: Unity can execute Editor scripts during import.
4. **Check the original engine version.** The workflow records it in `source-version.txt`. Unity 2020.3.49f1 is requested explicitly, but downgrading a newer game export can be unsupported. The patcher warns; changing a version file does not convert serialized formats.
5. **Configure Unity Personal credentials and eligibility.** See below. A Steam game license is not a Unity Editor build license.
6. **Expect source-level port work.** Decompiled C# can contain invalid constructs, platform APIs and missing dependencies. Steam stubs cannot be comprehensive without the real exported API surface. Separate `.asmdef` assemblies, plugins, input overloads, alternate mod-discovery paths and scenes need manual inspection when diagnostics identify them. If no enabled scenes are recovered, the build stops rather than inventing scene order.

## Resource policy, swap and temporary inputs

Earlier [Run #2](https://github.com/Daniel24KF/Rs/actions/runs/44980528497) and [Run #3](https://github.com/Daniel24KF/Rs/actions/runs/44980776451) stopped at the previous 14 GiB RAM / 45 GiB disk preflight. Run #3 measured **7.74 GiB RAM / 32.14 GiB free disk after cleanup**; privacy and credential-presence checks passed, but Unity activation and compilation were not attempted. At the owner's explicit request, the new defaults are **7 / 28 GiB**, allowing an experimental attempt on that standard runner.

**Swap consumes storage.** If a separate filesystem is unavailable, a 16 GiB swap file on the same 32.14 GiB filesystem leaves roughly 16.14 GiB before Unity installation and game extraction. The 28 GiB threshold is intentionally checked **before** allocating swap, not a promise of 28 GiB remaining afterward. Setup refuses to allocate without capacity for the swap file plus a 2 GiB reserve and warns if workspace disk falls below 28 GiB. It never overwrites an existing file. An `always()` step releases only this workflow-owned swap file at job end; if swapoff fails, it warns instead of deleting an active swap file. Ephemeral runner disposal completes cleanup; a self-hosted runner may require operator attention.

AssetRipper's export step alone receives `DOTNET_GCHeapHardLimit=0x180000000` (**6 GiB**, hexadecimal bytes) and `DOTNET_GCConserveMemory=9`. The Python exporter passes that environment to its AssetRipper child. The limit applies to .NET's managed heap, **not total process RSS**; native allocations and OS memory still need headroom. These values are not exported to Unity, the activation action, or subsequent build steps. Swap is slower than RAM and does not guarantee the export can fit or finish within job limits.

Downloaded game/tool ZIPs are already removed immediately after their respective extractions. Immediately after a successful export returns (including terminating/waiting for AssetRipper), `scripts/cleanup_export_inputs.py` also removes any leftover ZIPs, `work/game` (including nested raw inputs), `work/raw_build`, top-level `raw_build`, export staging and extracted AssetRipper tool files. It preserves `unity_project` and `logs`, refuses cleanup without an exported project, and guards against deleting the project through scratch/symlink paths. Cleanup occurs **before** mobile patching and Unity import. Inputs are not destructively cleaned after a failed export; private diagnostics remain available until runner disposal.

`scripts/check_runner_resources.py` publishes measured resources and failures as GitHub annotations plus `logs/runner-resources.json`. Privacy API failures are annotated explicitly. These annotations remain readable through the Checks API if full Actions log storage is inaccessible from Arena. APK verification is skipped when compilation was never attempted. These controls enable an attempt, not a guarantee of a working APK; disk exhaustion, OOM, licensing, recovered-source and runtime compatibility failures can still occur. If needed, choose a larger Linux x64 `runner_label` rather than assuming swap solves all resource constraints.

## Run #4 outcome and archive retrieval changes

[Run #4](https://github.com/Daniel24KF/Rs/actions/runs/44981513487) was watched through completion. It passed preflight, 16 GiB swap provisioning, Ubuntu dependencies, host Unity installation, Editor validation and Personal activation, then failed in **Download and validate owned archive**. License-return and swap-release steps completed. No AssetRipper export or APK compilation was reached. Full failed-log retrieval was blocked by this container's network access to GitHub's separate log-storage domain, and the Checks API exposed only a generic exit code; the exact low-level validation error could not be confirmed.

The follow-up uses `scripts/download_archive.py` and moves archive validation **before** Unity installation/activation. It preserves a cookie session and supports one retry only when Filebin returns its recognized **Heads up! / Proceed to download** page with a `verified` cookie supplied by Filebin. This is a supported session flow from Filebin's public source, **not a confirmed diagnosis of Run #4**. It does not scrape alternative download URLs, invent cookie values, solve CAPTCHAs, or retry arbitrary HTML indefinitely.

Each attempt records only safe metadata (HTTP status, content type, byte count and ZIP/HTML/non-ZIP classification) in private `logs/archive-download.json`. Response bodies, cookie values and signed redirect URLs are not stored in that report; the temporary cookie jar is deleted. Transfer failures, invalid ZIPs, checksum/path violations, and `7z` extraction failures now receive explicit GitHub error annotations, so the next run can identify the real input problem even if full log downloads remain unavailable. A valid ZIP must still be supplied: expired/removed files, truncated downloads or other archive formats cannot be transformed into the missing game by this workflow. ZIP/path and optional SHA-256 checks are not weakened.

## Unity Personal activation on the host

Choose one Unity Personal activation method in repository Actions secrets for **`Daniel24KF/Rs`**:

- **Account sign-in:** `UNITY_EMAIL` (preferred, matching the working ChickenWar setup) or `UNITY_USERNAME` (alias), plus `UNITY_PASSWORD`.
- **License file:** `UNITY_LICENSE` containing the valid `Unity_lic.ulf` text or base64 value. Buildalon's activation action reads this environment variable and tries the license file before falling back to account sign-in. The preflight accepts the license file instead of username/password and never prints the secret contents.

Do not paste credentials or license contents into chat or commit them. A license file must be valid for the runner/editor; an invalid or machine-bound `.ulf` can still fail activation. The previous run's `Invalid Credential` result means the username/password path failed; it does not test the license-file path.

```yaml
- uses: buildalon/activate-unity-license@v3
  env:
    UNITY_LICENSE: ${{ secrets.UNITY_LICENSE }}
  with:
    license: personal
    username: ${{ secrets.UNITY_EMAIL || secrets.UNITY_USERNAME }}
    password: ${{ secrets.UNITY_PASSWORD }}
    return-license: always
```

Unity is installed on the same host with `buildalon/unity-setup@v3`, `unity-version: '2020.3.49f1'`, `build-targets: Android`, and the Android SDK/NDK/OpenJDK modules. The setup action exports the Editor executable and exposes `unity-editor-path`; the workflow passes that output as `UNITY_EDITOR_PATH` to both build attempts. Ubuntu GTK/ALSA library names are selected with a `t64` fallback for newer runners.

If using account sign-in, Personal activation depends on Unity account eligibility, accepted terms, available seats, service/network availability, and compatibility with this Editor version. The `UNITY_LICENSE` option can avoid the sign-in step when its ULF is valid for this runner. Configuration checks do not prove activation will succeed.

The activation action provides its own post hook, which runs after the job's normal steps even when a later build step fails. Explicit `return-license: always` requests license return for Personal rather than the action's automatic shared-runner behavior. Return is best-effort: runner loss or an external licensing-service failure can still require seat cleanup in the Unity account. No second activation or competing manual return command is added.

**Security note:** the requested `allow-security-alert: 'true'` deliberately permits installing an old Editor flagged by Unity. It does not patch that Editor. Build only trusted recovered projects/archives, use an isolated ephemeral runner where possible, and review Unity's advisories before using it. Runtime extraction and all Unity execution stay on Actions, never in Arena.

### Optional legacy activation workflow

`request-activation.yml` remains an independent manual legacy diagnostic, guarded to this same repository. It is **not needed** for the APK workflow. Its deprecated GameCI action is off by default; its alternative attempts to create an ALF. An ALF is not a license, and support for manual activation is account/version dependent. The host Personal build does not consume that artifact.

## Run the build from a phone

After deployment and licensing setup:

1. Open the public `Daniel24KF/Rs` repository → Actions → **Build Android APK** → Run workflow.
2. Select the branch containing these files. GitHub normally exposes manual workflows after the workflow exists on the default branch, so merge the pull request first if the workflow is not listed. No alternate branch is created by this scaffold.
3. Supply an adequately sized runner label, the archive URL (refresh if expired), and preferably the archive's SHA-256.
4. Wait for the run. If it fails, download `port-diagnostics-*`; inspect the patch warnings, compiler report, source version and Unity/AssetRipper logs. A successful patcher run is not proof of a successful game port.
5. Only after a successful Unity build and APK verification, download the `Ravenfield_Mobile` artifact, extract `Ravenfield_Mobile.apk`, and install it on your own device. It is a personal debug-signed APK. A fresh runner may use a different debug key: uninstalling an old APK may be required and can delete app data. Back up mods/saves first. Stable private signing can be added later with a user-owned keystore in Secrets.

No build is automatically triggered before runner cost, privacy and license prerequisites are satisfied.

## Mod storage and compatibility

- Reliable app-private path: `Application.persistentDataPath + "/Mods"`, typically `/storage/emulated/0/Android/data/com.personal.ravenfieldmobile/files/Mods`. Android file managers may restrict writing here; use device-supported file transfer/ADB or add a Storage Access Framework importer.
- Best-effort direct scan: `/storage/emulated/0/Documents/RavenfieldMods`. Modern Android scoped storage can deny this path; the scaffold does not falsely claim legacy READ permission grants arbitrary Documents access. No broad all-files permission is requested.
- Place only compatible `.rfc`/`.rfl` files there. Discovery does not implement container conversion, custom scripts, metadata registration or workshop synchronization. Windows-built AssetBundles are not generally portable to Android. Rebuild from authorized mod source for Android and the matching Unity version. Shader substitution alone cannot convert platform serialization, texture formats, native plugins, or GPU bytecode.
- The runtime fallbacks approximate materials and can lose transparency, terrain/water effects, lighting and keyword behavior. Graphics API fallback does not guarantee driver stability.

## Lightweight local validation

These tests use synthetic source fixtures only; no game extraction, Unity process or APK compilation runs in Arena.

```sh
python3 -m unittest discover -s tests -v
python3 -m py_compile scripts/*.py
```

Current validation: **49 passing tests** covering bounded cookie-session retry, ZIP/HTML/error classification, safe download metadata and early archive validation, the 7/28 GiB resource thresholds, mocked swap allocation/fallback/failure cleanup, safe scratch cleanup, AssetRipper-only GC scope, resource annotations/reporting, skipped-build verification guards, exact repository workflow guards, host setup/CLI execution, two-secret preflight, license-return configuration, archive traversal/symlink rejection, safe call-site rewriting, mod-only filters, GUID preservation, repeatability, nonrecursive input fallback and bounded compiler fixes. Workflow YAML parses and all eight C# templates pass grammar parsing. Those checks are **not** a Unity API compile or device test. A full workflow linter could not be downloaded in this network-restricted container.

Use this only for your privately owned copy and permitted personal interoperability. Keep game data, generated Unity exports, licenses and APKs out of Git. `.gitignore` excludes those outputs; GitHub Actions artifacts are the only configured APK distribution path; assume artifacts are visible to repository viewers.
