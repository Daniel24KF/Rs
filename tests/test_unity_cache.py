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

    def test_cached_editor_restores_host_libraries_before_setup(self):
        step = self.step('Restore Linux system dependencies for cached Unity')
        self.assertIn("if: steps.unity_cache.outputs.cache-hit == 'true'", step)
        self.assertIn('timeout-minutes: 10', step)
        self.assertIn('bash scripts/install_cached_unity_runtime.sh', step)
        self.assertLess(self.workflow.index('- name: Restore Linux system dependencies'), self.workflow.index('- name: Install host Unity'))
        script = (ROOT / 'scripts/install_cached_unity_runtime.sh').read_text()
        self.assertIn('82e424d50e144320319414a1964d3a980abde4bc39fc7d8c2885819328cb5cb4', script)
        self.assertIn('sha256sum --check --status', script)
        self.assertIn('Pin-Priority: 100', script)
        self.assertIn('GITHUB_ACTIONS', script)
        validate = self.step('Validate installed host Editor')
        self.assertIn('ldd "$UNITY_EDITOR_PATH"', validate)
        self.assertIn('shared libraries are missing', validate)

    def test_library_cache_uses_actual_project_path_and_requested_key(self):
        restore = self.step('Restore private Android import Library')
        save = self.step('Save private Android import Library even after build failure')
        self.assertIn('uses: actions/cache@v4', restore)
        self.assertIn('uses: actions/cache/save@v4', save)
        for step in (restore, save):
            self.assertIn('path: unity_project/Library', step)
            self.assertIn("key: ravenfield-unity-library-v1-${{ hashFiles('scripts/**') }}", step)
            self.assertNotIn('work/project/Library', step)
        self.assertIn('restore-keys: ravenfield-unity-library-v1-', restore)
        self.assertIn("if: always() && github.event.repository.private == true && steps.unity_library.outputs.cache-hit != 'true'", save)
        self.assertLess(self.workflow.index('- name: Restore private Android import Library'),
                        self.workflow.index('- name: Compile ARM64'))
        self.assertLess(self.workflow.index('- name: Retry once only'),
                        self.workflow.index('- name: Save private Android import Library'))
        self.assertLess(self.workflow.index('- name: Save private Android import Library'),
                        self.workflow.index('- name: Release workflow-owned swap'))

    def test_public_runs_never_store_game_derived_outputs(self):
        for name in ('Restore private Android import Library',
                     'Save private Android import Library even after build failure',
                     'Upload APK to authenticated private Actions storage only',
                     'Upload private diagnostics (no assets or license files)'):
            with self.subTest(step=name):
                self.assertIn('github.event.repository.private == true', self.step(name))
        self.assertIn('RF_PRIVATE_DIAGNOSTICS: ${{ github.event.repository.private }}', self.workflow)
        self.assertIn('workflow_dispatch:', self.workflow)
        self.assertNotIn('pull_request:', self.workflow)
        self.assertNotIn('  push:', self.workflow)

    def test_complete_android_tools_required_before_save(self):
        validate = self.step('Validate installed host Editor')
        for tool in ('SDK/platform-tools/adb', 'NDK/ndk-build', 'OpenJDK/bin/java', 'SDK/build-tools'):
            self.assertIn(tool, validate)
        self.assertIn('Incomplete Unity Android installation', validate)
