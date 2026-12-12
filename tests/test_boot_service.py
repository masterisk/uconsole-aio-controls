from pathlib import Path, PurePosixPath
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import install_boot_service as service


class BootServiceTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix' and shutil.which('systemd-analyze'), 'systemd unit verifier is not installed')
    def test_systemd_accepts_generated_unit(self):
        with tempfile.TemporaryDirectory() as temporary:
            unit = Path(temporary) / service.SERVICE
            unit.write_text(service.unit_text('nobody', '/home/example/boot.json'))
            result = subprocess.run(['systemd-analyze', 'verify', '--man=no', str(unit)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_unit_runs_without_root_and_quotes_custom_paths(self):
        unit = service.unit_text('desktop', PurePosixPath('/home/desktop/config with % and $/boot.json'))
        self.assertIn('User=desktop', unit)
        self.assertIn('SupplementaryGroups=gpio', unit)
        self.assertIn('--apply-boot --config "/home/desktop/config with %% and $$/boot.json"', unit)
        self.assertIn('NoNewPrivileges=yes', unit)
        self.assertIn('WantedBy=multi-user.target', unit)
        self.assertNotIn('User=root', unit)
        for invalid_user in ('root', 'user\nExecStart=/bad'):
            with self.assertRaises(ValueError):
                service.unit_text(invalid_user, '/home/example/boot.json')
        with self.assertRaises(ValueError):
            service.unit_text('desktop', 'relative.json')

    def test_install_upgrade_and_remove_do_not_apply_hardware(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            library, units = base / 'library', base / 'units'
            runner = Mock()
            service.manage('desktop', '/home/desktop/boot.json', library=library, units=units, runner=runner)
            self.assertTrue((library / 'aio_controls.py').exists())
            self.assertIn('User=desktop', (units / service.SERVICE).read_text())
            self.assertEqual([call.args[0] for call in runner.call_args_list],
                             [['systemctl', 'daemon-reload'], ['systemctl', 'enable', service.SERVICE]])
            service.manage('desktop', '/home/desktop/boot.json', library=library, units=units, runner=runner)
            unrelated = library / 'keep.txt'
            unrelated.write_text('keep')
            service.manage(uninstall=True, library=library, units=units, runner=runner)
            self.assertFalse((units / service.SERVICE).exists())
            self.assertFalse((library / 'aio_controls.py').exists())
            self.assertEqual(unrelated.read_text(), 'keep')

    def test_unmanaged_service_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            (base / service.SERVICE).write_text('foreign service')
            runner = Mock()
            with self.assertRaises(ValueError):
                service.manage('desktop', '/home/desktop/boot.json', library=base / 'lib', units=base, runner=runner)
            runner.assert_not_called()
            self.assertEqual((base / service.SERVICE).read_text(), 'foreign service')
