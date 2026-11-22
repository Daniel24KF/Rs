#!/usr/bin/env python3
"""Configure only Android EditorPrefs, preserving unrelated preferences/licenses."""
import os
from pathlib import Path
import xml.etree.ElementTree as ET


def configure(editor, home):
    android = Path(editor).resolve().parent / 'Data/PlaybackEngines/AndroidPlayer'
    paths = {'AndroidSdkRoot': android / 'SDK', 'AndroidNdkRoot': android / 'NDK',
             'JdkPath': android / 'OpenJDK'}
    for name, tool in (('AndroidSdkRoot', 'platform-tools/adb'),
                       ('AndroidNdkRoot', 'ndk-build'), ('JdkPath', 'bin/java')):
        if not os.access(paths[name] / tool, os.X_OK):
            raise RuntimeError(f'Incomplete Android toolchain: {name}/{tool}')
    prefs = Path(home) / '.config/unity3d/prefs'
    tree = ET.parse(prefs) if prefs.exists() else ET.ElementTree(ET.Element('unity_prefs'))
    root = tree.getroot()
    if root.tag != 'unity_prefs':
        raise ValueError('Unexpected Unity preferences root; refusing to overwrite')
    # Unity 2020 also uses the versioned NDK preference.
    paths['AndroidNdkRootR19'] = paths['AndroidNdkRoot']
    for name, value in paths.items():
        for old in list(root.findall('pref')):
            if old.get('name') == name:
                root.remove(old)
        ET.SubElement(root, 'pref', name=name, type='string').text = str(value)
        print(f'Configured Unity Android preference {name}={value}', flush=True)
    prefs.parent.mkdir(parents=True, exist_ok=True)
    temp = prefs.with_suffix('.tmp')
    tree.write(temp, encoding='utf-8', xml_declaration=True)
    temp.chmod(0o600)
    temp.replace(prefs)


if __name__ == '__main__':
    configure(os.environ['UNITY_EDITOR_PATH'], Path.home())
