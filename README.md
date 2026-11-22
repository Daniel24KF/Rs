# Ravenfield Mobile — private interoperability build scaffold

**Status:** scripts and workflow definitions prepared and locally tested. No game archive was downloaded to Arena, no Unity build has run, and no APK has been produced. This is an experimental porting scaffold, not a verified automatic Ravenfield-to-Android converter.

## Deployment is currently blocked

GitHub authentication is available as `Daniel24KF`, but creating `Daniel24KF/rf-mobile-private` returned **`Resource not accessible by integration (createRepository)`**. Reconnect GitHub in Arena with permission to create repositories, or create an **empty private** repository named `rf-mobile-private` yourself. Nothing has been pushed to `Rs` as a substitute.

All session work remains on `arena/401245c5-rs`. Do not change branches to deploy these files. Once GitHub access is repaired, the pipeline can be published from this branch to the requested private repository after its privacy is checked. If uploading the provided clean source ZIP through GitHub's web UI, include the hidden `.github` directory; source archives contain no game data or credentials.

## What is included

```
.github/workflows/build-apk.yml
.github/workflows/request-activation.yml
scripts/export_project.py
scripts/patch_project.py
scripts/fix_compiler_errors.py
scripts/validate_archive.py
templates/Mobile/*.cs
templates/Editor/MobileBuild.cs
tests/test_pipeline.py
```

- A manual, private-repository-only build workflow; **no push or pull-request triggers**.
- Runner-only `curl -L` download of the supplied Ravenfield ZIP, optional known SHA-256 verification, archive safety validation and `7z` extraction. Expired Filebin HTML is rejected as an invalid ZIP.
- AssetRipper **1.1.7**, using its actual `AssetRipper_linux_x64.zip` release and verified localhost form endpoints. There is no invented `-i`/`-o` CLI, `.tar.xz` filename, or unverified animation-skip flag. Original animation clips are retained; export/animation failures stop the build with diagnostics rather than deleting animation data. The release digest is checked when GitHub supplies one.
- A conservative patcher preserving recovered `.meta` GUIDs. Steamworks source and SteamManager are excluded on Android, common Steam desktop APIs get a bounded no-op shim, and Steam plugin import metadata is disabled. It reports Steam as unavailable, never as authenticated or entitled. Unknown signatures remain compiler errors. It does **not** modify ownership checks to claim success.
- Local mod discovery adapters for literal RFC/RFL filesystem scans in `ModManager`. Unrecognized discovery implementations are reported for manual integration. Existing deserialization remains the game's responsibility.
- File/memory AssetBundle loader hooks (sync and async) and scene material fallback passes. Unsupported/custom PC shaders are approximated with `Standard` or `Mobile/Diffuse`, with basic color/texture preservation.
- A 1920×1080 scale-with-screen-size touch Canvas, safe-area anchors, independent pointer ownership and four context panels: infantry, ground vehicles, helicopters and fixed-wing aircraft. `SteelInput.GetAxis/GetButton/GetButtonDown/GetButtonUp` call sites are bridged where recognized; unrecognized aliases/overloads need inspection. The original input class is not recursively rewritten.
- A version-specific Unity Editor build method: Android ARM64 only, IL2CPP, Vulkan first/GLES3 fallback, multithreaded rendering, ASTC 6×6 overrides, APK output (not AAB), and fallback shader retention. Uses `game-ci/unity-builder@v4` with `androidExportType: androidPackage`; `androidAppBundle: false` is not a supported input on the current action.
- One bounded compiler-error repair/retry: qualify known ambiguous `UnityEngine.Object` static calls. It does **not** erase methods, invent missing APIs, add arbitrary `dynamic` stubs, or hide unresolved errors.
- APK existence/ARM64 IL2CPP checks, SHA-256, and authenticated private Actions artifacts with three-day retention. No Releases, Pages, external Filebin upload, extracted-asset commit, or public mirror.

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

1. **Keep the repository private.** Workflows refuse repositories that are public or not named `rf-mobile-private`. Do not later change visibility: Actions logs/artifacts follow repository access. Restrict collaborators and delete artifacts when finished.
2. **Provision an adequate runner.** `ubuntu-latest` is a label, not a 16 GB guarantee, especially for private repositories. The build checks actual RAM and at least 45 GiB free disk before downloading. Default minimum RAM is 14 GiB. Configure an eligible GitHub larger runner and enter its label if needed. Lowering the threshold can OOM; even 16 GB cannot guarantee AssetRipper will fit. Private Actions minutes, storage and larger runners may be billed. No automatic purchases are made.
3. **Use a trusted archive.** Optionally enter its known SHA-256 (strongly recommended). Never build unknown/untrusted recovered code while supplying Unity licensing credentials: Unity can execute Editor scripts during import. The download URL is visible to people who can see this private workflow/run; do not put bearer tokens in it.
4. **Check the original engine version.** The workflow records it in `source-version.txt`. Unity 2020.3.49f1 is requested explicitly, but downgrading a newer game export can be unsupported. The patcher warns; changing a version file does not convert serialized formats.
5. **Supply valid Unity licensing.** See below. A Steam game license is not a Unity Editor build license.
6. **Expect source-level port work.** Decompiled C# can contain invalid constructs, platform APIs and missing dependencies. Steam stubs cannot be comprehensive without the real exported API surface. Separate `.asmdef` assemblies, plugins, input overloads, alternate mod-discovery paths and scenes need manual inspection when diagnostics identify them. If no enabled scenes are recovered, the build stops rather than inventing scene order.

## Unity licensing: important correction

The requested `game-ci/unity-request-activation-file@v2` is **deprecated**. Its current `src/index.ts` unconditionally fails and points to [GameCI activation instructions](https://game.ci/docs/github/activation). It does not currently accept a working `unityVersion` input. Therefore a guaranteed one-click **free Personal `.ulf`** path cannot honestly be promised.

`request-activation.yml` contains the requested v2 action behind an **off-by-default diagnostic option**. The useful legacy attempt instead runs the Unity **2020.3.49f1** container's `-createManualActivationFile` command directly and uploads an ALF only if one actually exists. The workflow still fails if no ALF is generated. The image/tag and licensing server availability have not been runtime-tested here.

If Unity still permits manual activation for your account/license:

1. On your phone, open the private repository → **Actions** → **Request legacy Unity activation file** → **Run workflow**. Leave the deprecated-action option off.
2. Download and extract the private `Unity-2020.3.49f1-activation-request` artifact. Treat its hardware/account data as sensitive.
3. Visit <https://license.unity3d.com/manual>, upload the `.alf`, and follow Unity's instructions **if your license supports this path**. If Unity refuses Personal/manual activation, use its currently supported CI licensing method; generating another ALF does not override that policy.
4. Store the full valid `.ulf` contents as repository Actions secret **`UNITY_LICENSE`** under Settings → Secrets and variables → Actions. Where required by GameCI's supported activation method, also set **`UNITY_EMAIL`** and **`UNITY_PASSWORD`**. Enter these only into GitHub Secrets, never chat, source files or workflow-dispatch fields.

The build workflow currently requires `UNITY_LICENSE`. A supported serial/license-server setup may require deliberate changes to that preflight and GameCI environment; it is not automatically provisioned. If the license request workflow fails, inspect its private job logs and current GameCI guidance. No licensing checks are bypassed.

## Run the build from a phone

After deployment and licensing setup:

1. Open the **private `rf-mobile-private` repository** → Actions → **Build private Android APK** → Run workflow.
2. Select the branch containing these files. GitHub normally exposes manual workflows after the workflow exists on the default branch; for an empty new repository, the first pushed branch can be its default. No alternate branch is created by this scaffold.
3. Supply an adequately sized runner label, the archive URL (refresh if expired), and preferably the archive's SHA-256.
4. Wait for the run. If it fails, download `private-port-diagnostics-*`; inspect the patch warnings, compiler report, source version and Unity/AssetRipper logs. A successful patcher run is not proof of a successful game port.
5. Only after a successful Unity build and APK verification, download the private `Ravenfield_Mobile` artifact, extract `Ravenfield_Mobile.apk`, and install it on your own device. It is a personal debug-signed APK. A fresh runner may use a different debug key: uninstalling an old APK may be required and can delete app data. Back up mods/saves first. Stable private signing can be added later with a user-owned keystore in Secrets.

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

Current validation: **15 passing tests** covering archive traversal/symlink rejection, safe call-site rewriting, mod-only filters, GUID preservation, repeatability, nonrecursive input fallback and bounded compiler fixes. Workflow YAML parses and all eight C# templates pass grammar parsing. Those checks are **not** a Unity API compile or device test. A full workflow linter could not be downloaded in this network-restricted container.

Use this only for your privately owned copy and permitted personal interoperability. Keep game data, generated Unity exports, licenses and APKs out of Git. `.gitignore` excludes those outputs; private Actions artifacts are the only configured APK distribution path.
