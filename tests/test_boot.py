import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import aio_controls as app


class BootSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / 'boot.json'
        self.settings = app.BootSettings(self.path)

    def test_missing_preferences_make_no_hardware_writes(self):
        controller = Mock()
        self.assertEqual(app.apply_boot(self.settings, controller), 0)
        controller.set.assert_not_called()

    def test_save_update_and_remove_preserve_other_features(self):
        self.settings.set('GPS', True)
        self.settings.set('SDR', False, True)
        self.settings.set('GPS', False)
        self.assertEqual(self.settings.load(), {'GPS': {'on': False, 'allow_conflict': False},
                                               'SDR': {'on': False, 'allow_conflict': True}})
        self.settings.remove('GPS')
        self.assertEqual(set(self.settings.load()), {'SDR'})
        if os.name == 'posix':
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_malformed_configuration_is_rejected_before_any_writes(self):
        invalid = ['{', json.dumps({'version': True, 'features': {}}),
                   json.dumps({'version': 1, 'features': {'GPS': {'on': 'yes', 'allow_conflict': False}}}),
                   json.dumps({'version': 1, 'features': {'GPIO99': {'on': True, 'allow_conflict': True}}}),
                   json.dumps({'version': 1, 'features': {'GPS': {'on': True}}}),
                   json.dumps({'version': 1, 'features': {}, 'command': 'arbitrary'})]
        for text in invalid:
            with self.subTest(text=text):
                self.path.write_text(text)
                controller = Mock()
                with self.assertRaises(ValueError):
                    app.apply_boot(self.settings, controller)
                controller.set.assert_not_called()
                self.assertEqual(self.path.read_text(), text)

    def test_interrupted_save_preserves_previous_file(self):
        self.settings.set('GPS', True)
        original = self.path.read_text()
        with patch.object(app.os, 'replace', side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                self.settings.set('GPS', False)
        self.assertEqual(self.path.read_text(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_apply_restores_on_off_and_only_explicit_conflict_authorization(self):
        self.settings.set('GPS', True)
        self.settings.set('SDR', False, True)
        controller = Mock()
        with patch('builtins.print'):
            self.assertEqual(app.apply_boot(self.settings, controller), 0)
        self.assertEqual(controller.set.call_args_list[0].args, ('GPS', True))
        self.assertEqual(controller.set.call_args_list[0].kwargs, {'allow_conflict': False})
        self.assertEqual(controller.set.call_args_list[1].args, ('SDR', False))
        self.assertEqual(controller.set.call_args_list[1].kwargs, {'allow_conflict': True})

    def test_conflict_failure_is_reported_and_other_saved_features_are_attempted(self):
        self.settings.set('SDR', True)
        self.settings.set('GPS', False)
        controller = Mock()
        controller.set.side_effect = [RuntimeError('pin conflict'), None]
        with patch('builtins.print') as output:
            self.assertEqual(app.apply_boot(self.settings, controller), 1)
        self.assertEqual(controller.set.call_count, 2)
        self.assertTrue(any('pin conflict' in str(call) for call in output.call_args_list))

    def test_cli_is_headless_and_read_only_mode_cannot_be_combined_with_apply(self):
        self.settings.set('GPS', True)
        controller = Mock()
        with patch('sys.argv', ['aio-controls', '--config', str(self.path), '--apply-boot']), patch.object(app, 'Controller', return_value=controller), patch.object(app, 'gui') as gui, patch('builtins.print'):
            self.assertEqual(app.main(), 0)
            gui.assert_not_called()
        controller.set.assert_called_once_with('GPS', True, allow_conflict=False)
        controller.reset_mock()
        with patch('sys.argv', ['aio-controls', '--status', '--apply-boot']), patch('sys.stderr'):
            with self.assertRaises(SystemExit):
                app.main()
        controller.set.assert_not_called()
