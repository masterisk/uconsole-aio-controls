import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from unittest.mock import patch

import aio_controls as app

try:
    from PyQt6.QtWidgets import QApplication
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, 'PyQt6 is not installed')
class GuiTests(unittest.TestCase):
    def test_tray_icons_follow_confirmed_power_and_hide_on_read_failure(self):
        application = QApplication.instance() or QApplication([])
        states = {'GPS': app.State('op', 'hi', ''), 'LoRa': app.State('op', 'lo', ''),
                  'SDR': app.State('a3', 'hi', ''), 'Internal USB': app.State('ip', 'hi', '')}

        class FakeController:
            def read(self, name):
                value = states[name]
                if isinstance(value, Exception):
                    raise value
                return value

        def check_loop(qapp):
            window = next(w for w in qapp.topLevelWidgets() if w.windowTitle() == 'AIO Radio Controls')
            try:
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
            finally:
                window.timer.stop()
                for tray in window.feature_trays.values():
                    tray.hide()
                window.tray.hide()
                window.hide()
                window.deleteLater()
            return 0

        with patch.object(app, 'Controller', FakeController), patch.object(QApplication, 'exec', check_loop):
            self.assertEqual(app.gui(), 0)
