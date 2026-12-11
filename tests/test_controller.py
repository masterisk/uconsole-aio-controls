import subprocess
import unittest
from unittest.mock import Mock, patch

import aio_controls as app


class ControllerTests(unittest.TestCase):
    def test_real_output_formats_and_pin_selection(self):
        samples = [(27, '27: op -- pd | hi // GPIO27 = output', 'op', 'hi'),
                   (7, ' 7: a3    pu | lo // GPIO7 = SPI4_SCLK', 'a3', 'lo'),
                   (16, '16: ip    pd | lo // GPIO16 = input', 'ip', 'lo'),
                   (23, '23: no    -- | -- // GPIO23 = none', 'no', '--')]
        for pin, output, mode, level in samples:
            with self.subTest(pin=pin):
                state = app.parse_state(pin, output)
                self.assertEqual((state.mode, state.level), (mode, level))
        with self.assertRaises(ValueError):
            app.parse_state(27, samples[1][1])

    def test_conflict_is_read_only_without_confirmation(self):
        runner = Mock(return_value=subprocess.CompletedProcess([], 0, '7: a3 pu | hi // SPI4_SCLK', ''))
        controller = app.Controller(runner)
        with self.assertRaises(RuntimeError):
            controller.set('SDR', True)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(runner.call_args.args[0][1:], ['get', '7'])

    def test_exact_write_commands_and_readback(self):
        for on, level in ((True, 'hi'), (False, 'lo')):
            with self.subTest(on=on):
                runner = Mock(side_effect=[subprocess.CompletedProcess([], 0, '27: ip pd | lo', ''),
                                          subprocess.CompletedProcess([], 0, '', ''),
                                          subprocess.CompletedProcess([], 0, f'27: op -- pd | {level}', '')])
                result = app.Controller(runner).set('GPS', on)
                self.assertEqual(result.powered, on)
                self.assertEqual(runner.call_args_list[1].args[0][1:], ['set', '27', 'op', 'dh' if on else 'dl'])

    def test_failed_readback_is_not_reported_as_success(self):
        runner = Mock(return_value=subprocess.CompletedProcess([], 0, '27: op -- pd | lo', ''))
        with self.assertRaisesRegex(RuntimeError, 'read back'):
            app.Controller(runner).set('GPS', True)

    def test_errors_and_timeouts_are_propagated(self):
        runner = Mock(return_value=subprocess.CompletedProcess([], 1, '', 'permission denied'))
        with self.assertRaisesRegex(RuntimeError, 'permission denied'):
            app.Controller(runner).read('GPS')
        runner.side_effect = subprocess.TimeoutExpired('pinctrl', 3)
        with self.assertRaises(subprocess.TimeoutExpired):
            app.Controller(runner).read('GPS')

    def test_unknown_feature_cannot_address_an_arbitrary_pin(self):
        runner = Mock()
        with self.assertRaises(KeyError):
            app.Controller(runner).set('99', True)
        runner.assert_not_called()

    def test_status_does_not_write_or_launch_gui(self):
        runner = Mock(return_value=subprocess.CompletedProcess([], 0, '27: op -- pd | hi', ''))
        with patch.object(app, 'FEATURES', {'GPS': 27}), patch.object(app, 'Controller', return_value=app.Controller(runner)), patch('sys.argv', ['aio-controls', '--status']), patch('builtins.print'):
            self.assertEqual(app.main(), 0)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(runner.call_args.args[0][1:], ['get', '27'])
