from pathlib import Path
import tempfile
import unittest

from install import install


class InstallerTests(unittest.TestCase):
    def test_install_autostart_and_scoped_uninstall(self):
        with tempfile.TemporaryDirectory() as temporary:
            prefix = Path(temporary) / 'prefix with spaces'
            config = Path(temporary) / 'config'
            install(prefix, config_home=config)
            self.assertTrue((prefix / 'bin/aio-controls').exists())
            self.assertIn(str(prefix.resolve()), (prefix / 'bin/aio-controls').read_text())
            self.assertFalse((config / 'autostart/aio-controls.desktop').exists())
            install(prefix, autostart=True, config_home=config)
            self.assertTrue((config / 'autostart/aio-controls.desktop').exists())
            unrelated = prefix / 'share/uconsole-aio-controls/user-note.txt'
            unrelated.write_text('keep')
            install(prefix, uninstall=True, config_home=config)
            self.assertFalse((prefix / 'bin/aio-controls').exists())
            self.assertFalse((prefix / 'share/applications/aio-controls.desktop').exists())
            self.assertFalse((config / 'autostart/aio-controls.desktop').exists())
            self.assertEqual(unrelated.read_text(), 'keep')
