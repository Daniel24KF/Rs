from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from monitor_build import heartbeat


class AndroidPackagingTests(unittest.TestCase):
    def test_explicit_gradle_flags_heap_and_exit_status(self):
        for status in (0, 13):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                android = root / 'Editor/Data/PlaybackEngines/AndroidPlayer'
                java = android / 'OpenJDK/bin/java'
                java.parent.mkdir(parents=True)
                launcher = android / 'Tools/gradle/lib/gradle-launcher-6.1.1.jar'
                launcher.parent.mkdir(parents=True)
                launcher.touch()
                project = root / 'build/Android/Gradle'
                project.mkdir(parents=True)
                (project / 'settings.gradle').write_text("include ':launcher'\n")
                (project / 'gradle.properties').write_text('android.useAndroidX=true\norg.gradle.jvmargs=-Xmx9000m\n')
                java.write_text('#!/usr/bin/env python3\nimport json, os, sys\nfrom pathlib import Path\n'
                                'Path("argv.json").write_text(json.dumps(sys.argv[1:]))\n'
                                'project = Path(sys.argv[sys.argv.index("--project-dir")+1])\n'
                                'apk = project / "launcher/build/outputs/apk/debug/launcher-debug.apk"\n'
                                'apk.parent.mkdir(parents=True, exist_ok=True)\n'
                                'apk.write_bytes(b"synthetic test fixture, not a real APK")\n'
                                'print("synthetic Gradle progress", flush=True)\n'
                                'sys.exit(int(os.environ["MOCK_EXIT"]))\n')
                java.chmod(0o755)
                env = dict(os.environ, UNITY_EDITOR_PATH=str(root / 'Editor/Unity'), MOCK_EXIT=str(status))
                result = subprocess.run(['bash', str(ROOT / 'scripts/package_android.sh')],
                                        cwd=root, env=env, text=True, capture_output=True, timeout=15)
                self.assertEqual(result.returncode, status, result.stderr)
                argv = json.loads((root / 'argv.json').read_text())
                for flag in ('--no-daemon', '--stacktrace', '--info', '--max-workers=2', '-Xmx2048m'):
                    self.assertIn(flag, argv)
                props = (project / 'gradle.properties').read_text()
                self.assertIn('android.useAndroidX=true', props)
                self.assertNotIn('-Xmx9000m', props)
                self.assertIn('connectionTimeout=60000', props)
                self.assertIn('socketTimeout=60000', props)
                self.assertEqual((root / 'build/Android/Ravenfield_Mobile.apk').exists(), status == 0)
                self.assertIn('synthetic Gradle progress', result.stdout)

    def test_heartbeat_reports_resources_not_arguments(self):
        text = heartbeat(os.getppid(), [])
        self.assertIn('BUILD HEARTBEAT', text)
        self.assertIn('rss_MiB=', text)
        self.assertIn('cpu_s=', text)
        self.assertIn('MemAvailable:', text)
        self.assertNotIn('UNITY_PASSWORD', text)

    def test_export_phase_and_reimport_guards_are_present(self):
        text = (ROOT / 'templates/Editor/MobileBuild.cs').read_text()
        self.assertIn('RF_EXPORT_GRADLE', text)
        self.assertIn('exportGradle ? "../../build/Android/Gradle"', text)
        self.assertIn('RF MOBILE PHASE: BuildPipeline start', text)
        self.assertIn('settings.overridden && settings.format == TextureImporterFormat.ASTC_6x6', text)
        self.assertIn('RF MOBILE TEXTURES:', text)

    def test_archive_secret_and_explicit_repository_allowlist(self):
        build = (ROOT / '.github/workflows/build-apk.yml').read_text()
        utility = (ROOT / '.github/workflows/request-activation.yml').read_text()
        self.assertIn('secrets.GAME_ARCHIVE_URL || inputs.archive_url', build)
        self.assertIn("RF_EXPORT_GRADLE: 'true'", build)
        for text in (build, utility):
            self.assertIn('"rajaDevs/rs2"', text)
            self.assertIn('"Daniel24KF/Rs"', text)
        self.assertIn('repository: ${{ github.repository }}', utility)
