"""No physical devices and no network needed."""
from pathlib import Path
from unittest.mock import patch, Mock
import tempfile
import unittest
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'windows'))
import worker
from common import NEW,SOURCES
from test_offline import synthetic

class AssistantTests(unittest.TestCase):
    def test_select_bundle(self):
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t)/"inputs"
            folder.mkdir()
            self.assertRaises(ValueError,worker.locate,Path(t))
            for key in SOURCES:
                (folder/key).touch()
            self.assertEqual(worker.locate(Path(t)),folder)
            (folder/next(iter(NEW))).touch()
            self.assertRaises(ValueError,worker.locate,Path(t))

    def test_fresh_requires_permission(self):
        with patch.object(worker.device,'dialog',return_value=False) as confirm:
            self.assertRaises(ValueError,worker.route,synthetic(),64)
            self.assertEqual(confirm.call_args.args[1],"FIRST")

    def test_existing_never_shrinks(self):
        with patch.object(worker.device,'dialog',side_effect=AssertionError):
            pair = worker.gpt.prepare(synthetic(),'65766572-7974-4869-8e67-697366696e65')
            self.assertEqual(worker.route(pair),'install')

    def test_no_download_or_adb_for_recommended_tools(self):
        with tempfile.TemporaryDirectory() as t, patch.object(worker.device,'Device',side_effect=AssertionError), \
            patch.object(worker.portable,'acquire',side_effect=AssertionError), patch.object(worker.device,'dialog'), \
            patch.object(worker,'send'):
            worker.main(dict(mode='apps',items=['keyboard','gesture','game-touch'],source='',work=t))
            d=next(Path(t).glob('*/apps'))
            self.assertTrue((d/'安装所选工具.desktop').is_file())
            self.assertTrue((d/'launch.py').is_file())
            self.assertFalse((d/'ssh').exists())
            self.assertFalse((d/'client.pub').exists())

    def test_check_cannot_start_install(self):
        with tempfile.TemporaryDirectory() as t, patch.object(worker.device,'Device') as factory, \
            patch.object(worker.device,'dialog'), patch.object(worker,'send'), \
            patch.object(worker.portable,'prepare'), patch.object(worker,'ask',return_value=True), patch.object(worker.flash,'execute',side_effect=AssertionError):
            dev=Mock()
            dev.probe.return_value=synthetic()
            dev.free.return_value=91 << 30
            dev.hardware=worker.device.Hardware(12,256,"TEST","01")
            factory.return_value=dev
            worker.main(dict(mode='check',items=[],source='',work=t))
            dev.backup.assert_not_called()
            dev.adb.assert_not_called()
            dev.fastboot.assert_not_called()

if __name__=="__main__":
    unittest.main()
