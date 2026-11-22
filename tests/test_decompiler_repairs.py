from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from repair_decompiled_sources import repair_tmp, repair_zip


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

    def test_unknown_accessor_body_or_commented_shape_is_untouched(self):
        for text in ('[SpecialName] Transform ICanvasElement.get_transform() { return other.transform; }', '// [SpecialName] Transform ICanvasElement.get_transform() { return base.transform; }'):
            self.assertEqual(repair_tmp(text), (text, 0))
