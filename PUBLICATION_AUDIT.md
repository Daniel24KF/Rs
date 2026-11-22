# Publication readiness audit — 2026-11-22

## Verdict: NOT cleared for a visibility change

No known real credentials, Unity license files, or Ravenfield asset/binary files were found in the Git content examined. That is a scoped scan result, not a 100% security guarantee or copyright clearance. **Do not treat existing Actions caches, artifacts, logs, or annotations as private storage after making a repository public.**

No workflows were dispatched, no repository visibility/settings were changed, and no remote caches, artifacts, runs, branches, or history were deleted as part of this audit. The protective workflow edits are local working-tree changes, not deployed to the default branch.

## Scope and results

At audited HEAD `a1119c628e8be67d4958ab689eccfad7d78eeead`:

- Unshallowed the checkout and fetched all seven advertised remote branches and tags without switching the working branch.
- Examined all **41 reachable commits**, **131 distinct file blobs** totaling **908,514 bytes**, and **42 currently tracked files**. All five advertised PR heads matched fetched branch commits. No tags were advertised.
- Enumerated historical filenames as well as current `git ls-files`; checked blob contents for binary signatures/NUL bytes, archive/game/license/credential filenames, and Git LFS pointers.
- Found **no binary blobs, LFS pointers, `.ulf`, `.alf`, DLL, EXE, APK, `.assets`, `.resource`, `.resS`, AssetBundle, recovered Assets/Library directory, or other flagged game/media file paths** in that reachable history.
- Scanned every historical file blob and all commit-message bodies with `detect-secrets` (offline, without attempting credential verification). Reviewed all **18 findings**: synthetic credential/redaction test fixtures and public dependency-integrity SHA-256/SHA-512 hashes. No apparent real credentials found; no commit-message findings.
- Source files include interoperability templates and small source-repair patterns. This is not a legal assessment of copyright, licensing, redistribution rights, or the provenance of every source line.
- GitHub refused Secrets-list access with HTTP 403. Workflow references to `secrets.UNITY_USERNAME` / `secrets.UNITY_PASSWORD` are not credential values. Successful earlier activation is evidence those secrets were configured then, not independent proof of their current contents or that sensitive values exist nowhere else.
- The scan does not cover unadvertised/unreachable server-side objects, repository discussions/issues/PR text, every historical Actions log/artifact's contents, or external archive hosts. Existing artifact contents could not be downloaded in this environment because storage-host requests return EOF.

## Blocking findings outside the clean-file result

1. **Archive download link in Git history.** A direct game archive URL occurs in **22 historical workflow blobs**. It was removed from the current workflow, but this does not remove it from old commits, main, other branches, PR diffs, or run inputs. Revoke/remove the externally hosted archive link before publication; assess all historical links/inputs. Do not assume a formerly working link is expired or harmless.
2. **Game-derived Library cache.** GitHub reports cache ID `10926536307`, size **906,723,258 bytes**, with prefix `ravenfield-unity-library-v1-`. This contains recovered/imported game data. It is not a suitable public cache and was not downloaded or inspected here. It must be removed before any visibility change.
3. **Unity installation cache.** Cache ID `10916897620`, size **4,841,502,024 bytes**, holds the Editor/Android installation. It is saved before license activation by design, but its actual archive contents were not independently inspected. Review redistribution/access implications; clearing all caches before publication is the safer choice.
4. **Existing diagnostic artifacts.** GitHub lists **23 non-expired artifacts**, all named `private-port-diagnostics-1`. Naming an artifact “private” does not enforce privacy after a visibility change. These may contain recovered source context, paths and runtime logs. Preserve required evidence in genuinely private storage, then delete the repository copies before publication.
5. **Existing run logs/check annotations.** Earlier diagnostic reporting emitted recovered C# source excerpts into check annotations and streamed Unity logs. Artifact deletion alone does not remove these. Preserve needed diagnostics privately and remove affected workflow runs/logs; verify associated check annotations and PR surfaces are no longer exposed. Seek GitHub support if residual data cannot be removed.
6. **Other branches/default branch.** Changes on `arena/ae54b8f8-rs` do not sanitize `main` or other refs. No history rewrite, force-push, branch deletion, or merge was performed. A fresh sanitized public source-only repository while leaving this one private is often safer than changing this existing repository's visibility.

## Working-tree protections prepared

- Removed the build job's private-visibility condition and runtime “abort if public” API check; retained exact `Daniel24KF/Rs` identity, manual-only triggers, two-secret Unity activation and license-return behavior.
- Removed the hardcoded default archive download URL. Dispatch inputs are not a safe place for private bearer URLs or credentials in a public repository.
- Public runs do not restore/save the proprietary Library or upload APKs/diagnostic artifacts. The installation cache remains separately scoped to the Editor/Android toolchain, not account/license folders.
- Public runs suppress Unity/launcher streaming, recovered compiler source-context annotations and AssetRipper error tails. Private runs retain the original live diagnostics. This reduces exposure; it is not a complete redaction guarantee for every third-party action or arbitrary recovered Editor script.
- Kept license values out of script arguments and preflight messages, no shell tracing, and no license-file upload paths in the build workflow. The independent legacy ALF/diagnostic utility remains private-only.
- **97 local tests pass**, including exact repository guards, visibility-gated outputs/cache, public-mode log suppression, secret-redaction fixtures, and build exit-code preservation. Shell syntax, Python compilation and diff whitespace checks pass. No live Actions validation was attempted.

## Before changing visibility

Keep the repository private until the blockers above are resolved and verified. Remote cleanup is destructive and has intentionally not been performed without explicit approval. Do not rely on `.gitignore`, Actions Secrets, artifact names, or current-file cleanliness to sanitize historical data or cached game content. There is no claim that public builds will produce an APK, preserve the old private cache safely, or provide guaranteed unlimited/unbilled execution under every GitHub plan/runner configuration.
