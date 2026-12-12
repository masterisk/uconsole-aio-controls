import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import aio_controls as app

try:
    from PyQt6.QtWidgets import QApplication, QMessageBox
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, 'PyQt6 is not installed')
class GuiTests(unittest.TestCase):
    def run_window(self, check, config=None, answer=None):
        application = QApplication.instance() or QApplication([])
        states = {'GPS': app.State('op', 'hi', ''), 'LoRa': app.State('op', 'lo', ''),
                  'SDR': app.State('a3', 'hi', ''), 'Internal USB': app.State('ip', 'hi', '')}

        class FakeController:
            def __init__(self):
                self.fail_write = False
                self.writes = []

            def read(self, name):
                value = states[name]
                if isinstance(value, Exception):
                    raise value
                return value

            def set(self, name, on, allow_conflict=False):
                if self.fail_write:
                    raise RuntimeError('GPIO write failed')
                self.writes.append((name, on, allow_conflict))
                states[name] = app.State('op', 'hi' if on else 'lo', '')
                return states[name]

        def check_loop(qapp):
            window = next(w for w in qapp.topLevelWidgets() if w.windowTitle() == 'AIO Radio Controls' and w.isVisible())
            try:
                check(window, states)
            finally:
                window.timer.stop()
                for tray in window.feature_trays.values():
                    tray.hide()
                window.tray.hide()
                window.hide()
                window.deleteLater()
            return 0

        with tempfile.TemporaryDirectory() as temporary:
            config = config or Path(temporary) / 'boot.json'
            answer = answer if answer is not None else QMessageBox.StandardButton.Yes
            with patch.object(app, 'Controller', FakeController), patch.object(QApplication, 'exec', check_loop), patch.object(QMessageBox, 'warning'), patch.object(QMessageBox, 'question', return_value=answer):
                self.assertEqual(app.gui(config), 0)

    def test_tray_icons_follow_confirmed_power_and_hide_on_read_failure(self):
        def check(window, states):
            self.assertEqual([n for n, t in window.feature_trays.items() if t.isVisible()], ['GPS'])
            for name in states:
                states[name] = app.State('op', 'hi', '')
            window.refresh()
            self.assertTrue(all(t.isVisible() for t in window.feature_trays.values()))
            self.assertTrue(all(not t.icon().isNull() for t in window.feature_trays.values()))
            for name in states:
                states[name] = app.State('op', 'lo', '')
            states['GPS'] = RuntimeError('GPIO read failed')
            window.refresh()
            self.assertFalse(any(t.isVisible() for t in window.feature_trays.values()))
            self.assertEqual(window.rows['GPS'][1].text(), 'Unavailable')
            self.assertFalse(window.boot_settings.path.exists())
        self.run_window(check)

    def test_remember_tracks_successful_writes_and_can_be_disabled(self):
        def check(window, states):
            window.boot_checks['GPS'].setChecked(True)
            self.assertTrue(window.boot_settings.load()['GPS']['on'])
            self.assertEqual(window.controller.writes, [])
            window.change('GPS', False)
            self.assertFalse(window.boot_settings.load()['GPS']['on'])
            window.controller.fail_write = True
            window.change('GPS', True)
            self.assertFalse(window.boot_settings.load()['GPS']['on'])
            window.boot_reassign['GPS'].setChecked(True)
            self.assertTrue(window.boot_settings.load()['GPS']['allow_conflict'])
            window.boot_checks['GPS'].setChecked(False)
            self.assertEqual(window.boot_settings.load(), {})
            self.assertFalse(window.boot_reassign['GPS'].isEnabled())
        self.run_window(check)

    def test_unconfigured_pin_is_not_saved_and_reassignment_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Path(temporary) / 'boot.json'
            app.BootSettings(config).set('SDR', True)
            def check(window, states):
                window.boot_checks['Internal USB'].setChecked(True)
                self.assertFalse(window.boot_checks['Internal USB'].isChecked())
                self.assertNotIn('Internal USB', window.boot_settings.load())
                window.boot_reassign['SDR'].setChecked(True)
                self.assertFalse(window.boot_reassign['SDR'].isChecked())
                self.assertFalse(window.boot_settings.load()['SDR']['allow_conflict'])
                self.assertEqual(window.controller.writes, [])
            self.run_window(check, config, QMessageBox.StandardButton.Cancel)

    def test_invalid_boot_file_leaves_live_controls_available_without_overwriting_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Path(temporary) / 'boot.json'
            config.write_text('{')
            def check(window, states):
                self.assertTrue(all(not check.isEnabled() for check in window.boot_checks.values()))
                self.assertTrue(window.rows['GPS'][3].isEnabled())
                self.assertEqual(config.read_text(), '{')
                self.assertEqual(window.controller.writes, [])
            self.run_window(check, config)
