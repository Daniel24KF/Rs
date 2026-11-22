from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class UnityInstallationCacheTests(unittest.TestCase):
    def setUp(self):
        self.workflow = (ROOT / '.github/workflows/build-apk.yml').read_text()

    def step(self, name):
        return self.workflow.split('- name: ' + name, 1)[1].split('\n      - ', 1)[0]

    def test_setup_has_ten_minute_timeout_and_fixed_cached_install_path(self):
        setup = self.step('Install host Unity 2020.3.49f1 and Android toolchain')
        self.assertIn('timeout-minutes: 10', setup)
        self.assertIn('install-path: /home/runner/Unity/Hub/Editor', setup)
        self.assertIn("cache-installation: 'false'", setup)
        self.assertIn('uses: buildalon/unity-setup@v3', setup)

    def test_cache_exact_version_platform_modules_only(self):
        cache = self.step('Restore cached Unity Editor and Android toolchain')
        self.assertIn('uses: actions/cache@v4', cache)
        self.assertIn('path: /home/runner/Unity/Hub/Editor', cache)
        self.assertIn('unity-${{ runner.os }}-${{ runner.arch }}-2020.3.49f1-android-sdk-ndk-jdk-v1', cache)
        self.assertNotIn('restore-keys:', cache)
        self.assertNotIn('unity_project', cache)
        self.assertNotIn('.local/share/unity3d', cache)
        self.assertLess(self.workflow.index('uses: actions/cache@v4'), self.workflow.index('uses: buildalon/unity-setup@v3'))

    def test_cache_save_runs_before_compilation_or_license_activation(self):
        save = self.step('Save validated Unity and Android installation before compilation')
        self.assertIn('uses: actions/cache/save@v4', save)
        self.assertIn("if: steps.unity_cache.outputs.cache-hit != 'true'", save)
        self.assertIn('key: unity-${{ runner.os }}-${{ runner.arch }}-2020.3.49f1-android-sdk-ndk-jdk-v1', save)
        self.assertNotIn('steps.unity_cache.outputs.cache-primary-key', save)
        self.assertIn('path: /home/runner/Unity/Hub/Editor', save)
        self.assertLess(self.workflow.index('- name: Validate installed host Editor'), self.workflow.index('uses: actions/cache/save@v4'))
        self.assertLess(self.workflow.index('uses: actions/cache/save@v4'), self.workflow.index('uses: buildalon/activate-unity-license@v3'))

    def test_complete_android_tools_required_before_save(self):
        validate = self.step('Validate installed host Editor')
        for tool in ('SDK/platform-tools/adb', 'NDK/ndk-build', 'OpenJDK/bin/java', 'SDK/build-tools'):
            self.assertIn(tool, validate)
        self.assertIn('Incomplete Unity Android installation', validate)
