from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from preserve_steam_data import data_only, preserve, remove_own_type, PREFIX, SUFFIX


class SteamDataTests(unittest.TestCase):
    def test_only_steam_data_or_known_metadata_classes(self):
        for declaration in ('public struct InputHandle_t { public ulong value; }', 'public enum EInputActionOrigin { None = 0 }', 'public class CallbackIdentityAttribute : Attribute {}', 'public interface ICallbackData {}'):
            self.assertTrue(data_only('namespace Steamworks { ' + declaration + ' }'))
        for declaration in ('public static class SteamAPI { public static bool Init() { return true; } }', 'public struct Handle { public void Run() { NativeMethods.Run(); } }', 'public class Unknown {}', 'public struct Handle { [DllImport("sdk")] public static extern int Native(); }'):
            self.assertFalse(data_only('namespace Steamworks { ' + declaration + ' }'))
        self.assertFalse(data_only('namespace Game { public struct Handle {} }'))

    def test_expanded_platform_shim_does_not_claim_success_or_entitlement(self):
        text = (ROOT / 'templates/Mobile/SteamworksShim.cs').read_text()
        self.assertNotIn('return true;', text)
        self.assertNotIn('DllImport', text)
        for method in ('GetFriendCount', 'GetFriendByIndex', 'GetFriendPersonaName', 'CreateItem', 'SubmitItemUpdate', 'StartItemUpdate', 'GetQueryUGCPreviewURL', 'GetConnectedControllers', 'GetAnalogActionOrigins', 'GetDigitalActionOrigins'):
            self.assertIn(method + '(', text)
        self.assertIn('Init(bool bExplicitlyCallRunFrame) { return false; }', text)
        self.assertIn('processed = 0; total = 0;', text)
        self.assertIn('return UGCQueryHandle_t.Invalid;', text)
        self.assertIn('return UGCUpdateHandle_t.Invalid;', text)
        self.assertIn('return SteamAPICall_t.Invalid;', text)

    def test_managed_dto_codec_allowed_but_api_context_helper_rejected(self):
        self.assertTrue(data_only('namespace Steamworks { public struct Detail { public string Name() { return InteropHelp.ByteArrayToStringUTF8(buffer); } } }'))
        self.assertFalse(data_only('namespace Steamworks { public struct Detail { public void Run() { InteropHelp.TestIfAvailableClient(); } } }'))

    def test_dependency_closure_avoids_unrelated_native_dependent_dtos(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sdk = root / 'Assets/Scripts/Steamworks.NET'
            sdk.mkdir(parents=True)
            (sdk / 'Details.cs').write_text(PREFIX + 'namespace Steamworks { public struct Details { public string Name() { return InteropHelp.ByteArrayToStringUTF8(buffer); } public byte[] buffer; } }' + SUFFIX)
            unrelated = PREFIX + 'namespace Steamworks { public struct NetworkEvent { public NativeIdentity identity; } }' + SUFFIX
            (sdk / 'NetworkEvent.cs').write_text(unrelated)
            shim = root / 'Assets/Scripts/Mobile/SteamworksShim.cs'
            shim.parent.mkdir(parents=True)
            shim.write_text('namespace Steamworks { public class Shim { public Details details; } }')
            kept, _ = preserve(root, root / 'report.json')
            self.assertEqual(len(kept), 1)
            self.assertEqual((sdk / 'NetworkEvent.cs').read_text(), unrelated)
            codec = (sdk / 'RFMobileManagedInteropHelp.cs').read_text()
            self.assertIn('Encoding.UTF8.GetString', codec)
            self.assertNotIn('NativeMethods', codec)
            self.assertFalse((shim.parent / 'RFMobileManagedInteropHelp.cs').exists())

    def test_duplicate_own_data_removed_not_api_or_other_data(self):
        text = 'namespace Steamworks { public struct AppId_t { public int Id; public int Hash() { return Id; } } public struct Other {} public static class SteamAPI {} }'
        updated, changed = remove_own_type(text, 'AppId_t')
        self.assertTrue(changed)
        self.assertNotIn('struct AppId_t', updated)
        self.assertIn('struct Other', updated)
        self.assertIn('static class SteamAPI', updated)
        self.assertEqual(remove_own_type(updated, 'AppId_t'), (updated, False))

    def test_preserves_original_values_and_keeps_native_sources_wrapped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sdk = root / 'Assets/Scripts/Steamworks.NET'
            sdk.mkdir(parents=True)
            data = 'namespace Steamworks { public struct AppId_t { public uint m_AppId; } }'
            (sdk / 'AppId_t.cs').write_text(PREFIX + data + SUFFIX)
            native = PREFIX + 'namespace Steamworks { public class SteamAPI { public static bool Init() { return NativeMethods.Init(); } } }' + SUFFIX
            (sdk / 'SteamAPI.cs').write_text(native)
            shim = root / 'Assets/Scripts/Mobile/SteamworksShim.cs'
            shim.parent.mkdir(parents=True)
            shim.write_text('namespace Steamworks { public struct AppId_t { public uint fallback; } public static class SteamAPI { public static bool Init() { return false; } } }')
            kept, removed = preserve(root, root / 'report.json')
            self.assertEqual(len(kept), 1)
            self.assertEqual(removed, ['AppId_t'])
            self.assertEqual((sdk / 'AppId_t.cs').read_text(), data)
            self.assertEqual((sdk / 'SteamAPI.cs').read_text(), native)
            self.assertIn('return false;', shim.read_text())
            self.assertNotIn('struct AppId_t', shim.read_text())
