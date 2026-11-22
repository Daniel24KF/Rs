#!/usr/bin/env python3
"""Conservative, repeatable export patcher; never invent/delete game method bodies.

Templates contain only original interoperability code. Unrecognized APIs remain
compiler errors and are reported, not automatically replaced with empty methods.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
MARKER = '// RF_MOBILE_DESKTOP_ONLY\n'


def code_mask(text):
    """Same-length C# code-only view, so rewrites cannot hit comments or strings."""
    pattern = r'@"(?:""|[^"])*"|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/'
    return re.sub(pattern, lambda m: re.sub(r'[^\n]', ' ', m.group()), text)


def rewrite_calls(text):
    mask = code_mask(text)
    patterns = [
        (r'(?<![\w.:])(?:global::)?SteelInput\s*\.\s*(GetAxis|GetButton|GetButtonDown|GetButtonUp)\s*\(',
         lambda m: 'global::RFMobile.MobileInput.' + m.group(1) + '('),
        (r'(?<![\w.:])(?:global::)?(?:UnityEngine\s*\.\s*)?AssetBundle\s*\.\s*(LoadFromFile|LoadFromFileAsync|LoadFromMemory|LoadFromMemoryAsync)\s*\(',
         lambda m: 'global::RFMobile.MobileAssetBundles.' + m.group(1) + '('),
    ]
    edits = []
    for pattern, replacement in patterns:
        edits.extend((m.start(), m.end(), replacement(m)) for m in re.finditer(pattern, mask))
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text, len(edits)


def rewrite_mod_calls(text):
    """Only redirect enumerations with a literal RFC/RFL glob; leave other I/O alone."""
    mask = code_mask(text)
    pattern = r'(?<![\w.:])(?:global::)?(?:System\s*\.\s*IO\s*\.\s*)?Directory\s*\.\s*(GetFiles|EnumerateFiles)\s*\('
    edits = []
    for match in re.finditer(pattern, mask):
        depth, first, second = 0, None, None
        for index in range(match.end(), len(mask)):
            char = mask[index]
            if char in '([{':
                depth += 1
            elif char in ')]}':
                if depth == 0:
                    second = index
                    break
                depth -= 1
            elif char == ',' and depth == 0:
                if first is None:
                    first = index + 1
                else:
                    second = index
                    break
        if first is None or second is None:
            continue
        glob = text[first:second].strip().lower()
        if glob not in ('"*.rfc"', '"*.rfl"', '@"*.rfc"', '@"*.rfl"'):
            continue
        edits.append((match.start(), match.end(), 'global::RFMobile.MobileModCatalog.' + match.group(1) + '('))
    for start, end, replacement in reversed(edits):
        text = text[:start] + replacement + text[end:]
    return text, len(edits)


def patch(project, report_path):
    project = Path(project)
    assets = project / 'Assets'
    if not assets.is_dir() or not (project / 'ProjectSettings').is_dir():
        raise ValueError('Expected Assets/ and ProjectSettings/ in exported Unity project')
    report = {'schema': 1, 'rewritten_calls': 0, 'desktop_only_sources': [],
              'plugin_metadata_disabled': [], 'warnings': [], 'files': {}}
    mobile = assets / 'Scripts/Mobile'
    editor = assets / 'Editor/RFMobile'
    original = list(assets.rglob('*.cs'))
    steam_managers = []
    mod_managers = []
    steel_inputs = []
    for file in original:
        if mobile in file.parents or editor in file.parents:
            continue
        text = file.read_text(encoding='utf-8-sig')
        mask = code_mask(text)
        # Preserve .meta GUIDs and desktop source. Android never imports the native SDK.
        sdk = bool(re.search(r'\bnamespace\s+Steamworks\b', mask))
        manager = bool(re.search(r'\bclass\s+SteamManager\b', mask))
        if manager:
            steam_managers.append(file)
        if sdk or manager:
            if not text.startswith(MARKER):
                text = MARKER + '#if !UNITY_ANDROID\n' + text + '\n#endif\n'
            report['desktop_only_sources'].append(str(file.relative_to(project)))
        else:
            if re.search(r'\bclass\s+ModManager\b', mask):
                mod_managers.append(file)
                text, count = rewrite_mod_calls(text)
                report.setdefault('mod_enumerations_redirected', 0)
                report['mod_enumerations_redirected'] += count
                if count == 0:
                    report['warnings'].append('No literal RFC/RFL enumerations in ModManager. Wire MobileModCatalog into its inspected discovery path.')
            if re.search(r'\bclass\s+SteelInput\b', mask):
                steel_inputs.append(file)
                # Do not route the fallback implementation back into itself.
            else:
                text, count = rewrite_calls(text)
                report['rewritten_calls'] += count
        file.write_text(text, encoding='utf-8')
    # Prevent Steam DLLs/native plugins from entering any player; sources use the shim.
    for meta in assets.rglob('*.meta'):
        if 'steam' not in meta.name.lower():
            continue
        text = meta.read_text(encoding='utf-8-sig')
        if 'PluginImporter:' not in text:
            continue
        text = re.sub(r'(\benabled:\s*)1\b', r'\g<1>0', text)
        meta.write_text(text)
        report['plugin_metadata_disabled'].append(str(meta.relative_to(project)))
    for source in (ROOT / 'templates').rglob('*'):
        if not source.is_file():
            continue
        relative = source.relative_to(ROOT / 'templates')
        destination = (mobile / Path(*relative.parts[1:]) if relative.parts[0] == 'Mobile'
                       else editor / Path(*relative.parts[1:]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        # Deterministic GUIDs for injected files; never alter recovered GUIDs.
        meta = destination.with_name(destination.name + '.meta')
        if not meta.exists():
            guid = hashlib.sha256(('rf-mobile/' + relative.as_posix()).encode()).hexdigest()[:32]
            meta.write_text('fileFormatVersion: 2\nguid: ' + guid + '\n')
    # Version change is explicit, not evidence that a downgrade is safe.
    version = project / 'ProjectSettings/ProjectVersion.txt'
    if version.exists() and '2020.3.49f1' not in version.read_text():
        report['warnings'].append('Source engine differs from 2020.3.49f1; downgrade may fail or lose serialized data.')
    version.write_text('m_EditorVersion: 2020.3.49f1\n')
    packages = project / 'Packages/manifest.json'
    packages.parent.mkdir(exist_ok=True)
    manifest = json.loads(packages.read_text()) if packages.exists() else {'dependencies': {}}
    manifest.setdefault('dependencies', {}).setdefault('com.unity.ugui', '1.0.0')
    packages.write_text(json.dumps(manifest, indent=2) + '\n')
    # Keep mobile helper types and reflected recovered entry points available under IL2CPP.
    (mobile / 'link.xml').write_text('<linker><assembly fullname="Assembly-CSharp" preserve="all" /></linker>\n')
    for name, found in [('ModManager', mod_managers), ('SteelInput', steel_inputs)]:
        if not found:
            report['warnings'].append(name + ' source not found; its game integration needs inspection.')
    report['warnings'] += [
        'Steam shim covers a bounded API subset. Unknown signatures must be adapted from compiler diagnostics.',
        'Mod discovery is not mod deserialization. RFC/RFL Windows bundles need Android-compatible rebuilds.',
        'Reflection bridge, bot cap, vehicle classification and touch bindings require on-device validation.',
        'Direct Documents access can be denied by Android scoped storage. App-private Mods is supported.',
        'Unsupported shaders are approximated, not translated; shader replacement can change appearance.'
    ]
    for file in sorted(mobile.rglob('*')):
        if file.is_file():
            report['files'][str(file.relative_to(project))] = hashlib.sha256(file.read_bytes()).hexdigest()
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=Path('unity_project'))
    parser.add_argument('--report', type=Path, default=Path('logs/patch-report.json'))
    args = parser.parse_args()
    report = patch(args.project, args.report)
    print(f"Patched {report['rewritten_calls']} input/bundle calls; see {args.report} for limitations.")


if __name__ == '__main__':
    main()
