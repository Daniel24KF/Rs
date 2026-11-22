from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from repair_decompiled_sources import repair_hash, repair_tile, repair_tmp, repair_unsafe, repair_zip


class DecompiledRepairTests(unittest.TestCase):
    def fixture(self):
        return '''private EventHandler<SaveProgressEventArgs> m_SaveProgress;
public event EventHandler<SaveProgressEventArgs> SaveProgress {
add { Interlocked.CompareExchange(ref this.m_SaveProgress, value, null); }
remove { Interlocked.CompareExchange(ref this.m_SaveProgress, null, value); }
}
void Example() {
EventHandler<SaveProgressEventArgs> progress = this.SaveProgress;
if (this.SaveProgress != null) { progress(this, data); }
this.SaveProgress += handler;
this.SaveProgress -= handler;
string s = "this.SaveProgress"; // this.SaveProgress
}
'''

    def test_delegate_reads_repaired_but_subscription_and_accessors_preserved(self):
        text = self.fixture()
        updated, count = repair_zip(text)
        self.assertEqual(count, 2)
        self.assertIn('progress = this.m_SaveProgress;', updated)
        self.assertIn('if (this.m_SaveProgress != null)', updated)
        self.assertIn('this.SaveProgress += handler;', updated)
        self.assertIn('this.SaveProgress -= handler;', updated)
        self.assertIn('"this.SaveProgress"; // this.SaveProgress', updated)
        self.assertIn('progress(this, data);', updated)
        self.assertEqual(repair_zip(updated), (updated, 0))

    def test_no_backing_field_or_explicit_accessor_no_rewrite(self):
        for text in (self.fixture().replace('m_SaveProgress;', 'unrelated;'), self.fixture().replace('Interlocked.CompareExchange', 'OtherOperation')):
            self.assertEqual(repair_zip(text), (text, 0))

    def test_event_clear_uses_backing_delegate(self):
        text = self.fixture().replace('SaveProgress', 'ZipError') + '\nvoid Clear() { this.ZipError = null; }'
        updated, _ = repair_zip(text)
        self.assertIn('this.m_ZipError = null;', updated)

    def test_tmp_accessor_keeps_return_and_interface_type(self):
        text = '[SpecialName]\nTransform ICanvasElement.get_transform()\n{\n return base.transform;\n}'
        updated, count = repair_tmp(text)
        self.assertEqual(count, 1)
        self.assertEqual(updated, 'Transform ICanvasElement.transform { get { return base.transform; } }')
        self.assertEqual(repair_tmp(updated), (updated, 0))

    def test_inspected_static_factory_assignment_keeps_delegate(self):
        text = 'private EventHandler<ReadProgressEventArgs> m_ReadProgress;\nvoid Read() { zipFile.ReadProgress = readProgress; }'
        updated, count = repair_zip(text)
        self.assertEqual(count, 1)
        self.assertIn('zipFile.m_ReadProgress = readProgress;', updated)
        self.assertEqual(repair_zip(updated), (updated, 0))

    def test_inspected_unsafe_wrappers_forward_refs_to_official_dependency(self):
        text = '''public unsafe static ref T AsRef<T>(void* source) { return ref *(T*)source; }
public static ref T AsRef<T>(in T source) { return ref source; }
public static ref T Unbox<T>(object box) where T : struct { return ref (T)box; }
'''
        updated, count = repair_unsafe(text)
        self.assertEqual(count, 3)
        self.assertIn('return ref System.Runtime.CompilerServices.Unsafe.AsRef<T>(source);', updated)
        self.assertIn('return ref System.Runtime.CompilerServices.Unsafe.AsRef(in source);', updated)
        self.assertIn('return ref System.Runtime.CompilerServices.Unsafe.Unbox<T>(box);', updated)
        self.assertEqual(repair_unsafe(updated), (updated, 0))
        self.assertEqual(repair_unsafe('// ' + text.splitlines()[0]), ('// ' + text.splitlines()[0], 0))

    def test_tile_conversion_uses_existing_fixed_point_operator(self):
        text = 'size = new Int2(((Int3)vector).x, ((Int3)vector).y);'
        operator = 'public static explicit operator Int3(Vector3 value) { return new Int3(value); }'
        updated, count = repair_tile(text, operator)
        self.assertEqual(count, 1)
        self.assertEqual(updated, 'size = new Int2(((Int3)(Vector3)vector).x, ((Int3)(Vector3)vector).y);')
        self.assertEqual(repair_tile(updated, operator), (updated, 0))
        self.assertEqual(repair_tile(text, '// ' + operator), (text, 0))
        self.assertEqual(repair_tile(text, ''), (text, 0))
        self.assertEqual(repair_tile('// ' + text, operator), ('// ' + text, 0))

    def test_inspected_hash_uses_unchecked_wrapping_without_changing_formula(self):
        text = 'public override int GetHashCode() { return ((1120554560 * -1521134295 + id) * -1521134295 + path); }'
        updated, count = repair_hash(text, 1120554560)
        self.assertEqual(count, 1)
        self.assertIn('return unchecked(((1120554560 * -1521134295 + id) * -1521134295 + path));', updated)
        self.assertEqual(repair_hash(updated, 1120554560), (updated, 0))
        self.assertEqual(repair_hash(text, -710470044), (text, 0))

    def test_inspected_nested_lua_hash_and_map_hash_files_are_repaired(self):
        import tempfile
        from repair_decompiled_sources import repair
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for relative, seed in (('MapEditor/AudioAsset.cs', 876241793), ('Lua/ObjectCache.cs', 1781202625), ('MoonSharp/Interpreter/Interop/CustomConvertersCollection.cs', -1781160927)):
                file = root / 'Assets/Scripts/Assembly-CSharp' / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(f'public override int GetHashCode() {{ return ({seed} * -1521134295 + value); }}')
            changed = repair(root, root / 'report.json')
            self.assertEqual(len(changed), 3)
            for relative in changed:
                self.assertIn('return unchecked(', (root / relative).read_text())
            self.assertEqual(repair(root, root / 'report.json'), {})

    def test_circle_hash_repair_is_method_scoped(self):
        text = 'public int CircleHashCode() { return (1584462887 * -1521134295 + position); }'
        self.assertEqual(repair_hash(text, 1584462887), (text, 0))
        updated, count = repair_hash(text, 1584462887, 'CircleHashCode')
        self.assertEqual(count, 1)
        self.assertIn('return unchecked((1584462887 * -1521134295 + position));', updated)

    def test_unknown_accessor_body_or_commented_shape_is_untouched(self):
        for text in ('[SpecialName] Transform ICanvasElement.get_transform() { return other.transform; }', '// [SpecialName] Transform ICanvasElement.get_transform() { return base.transform; }'):
            self.assertEqual(repair_tmp(text), (text, 0))
