#!/usr/bin/python3
"""Small HackerGadgets AIO V2 power control, using the vendor GPIO mapping.

GUI: python3 aio_controls.py
Read-only CLI: python3 aio_controls.py --status
Optional boot restoration uses a separately installed service (gpio group).
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass

FEATURES = {"GPS": 27, "LoRa": 16, "SDR": 7, "Internal USB": 23}


class BootSettings:
    """Validate and atomically save power preferences, never arbitrary GPIOs."""
    def __init__(self, path=None):
        directory = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
        self.path = Path(path) if path else directory / 'uconsole-aio-controls/boot.json'

    def load(self):
        try:
            text = self.path.read_text(encoding='utf-8')
        except FileNotFoundError:
            return {}
        data = json.loads(text)
        if not isinstance(data, dict) or set(data) != {'version', 'features'} or type(data['version']) is not int or data['version'] != 1:
            raise ValueError('Invalid boot settings format; no settings were changed.')
        features = data['features']
        if not isinstance(features, dict) or set(features) - FEATURES.keys():
            raise ValueError('Boot settings contain an unknown feature.')
        for entry in features.values():
            if not isinstance(entry, dict) or set(entry) != {'on', 'allow_conflict'} or any(type(value) is not bool for value in entry.values()):
                raise ValueError('Each boot setting must contain boolean on and allow_conflict values.')
        return features

    def set(self, name, on, allow_conflict=False):
        if name not in FEATURES or type(on) is not bool or type(allow_conflict) is not bool:
            raise ValueError('Invalid boot power preference.')
        features = self.load()
        features[name] = {'on': on, 'allow_conflict': allow_conflict}
        self._save(features)

    def remove(self, name):
        features = self.load()
        features.pop(name, None)
        self._save(features)

    def _save(self, features):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as stream:
                temporary = stream.name
                json.dump({'version': 1, 'features': features}, stream, indent=2)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)


def apply_boot(settings, controller=None):
    # Validate the complete file before issuing any hardware commands.
    features = settings.load()
    controller = Controller() if controller is None else controller
    failures = 0
    for name, entry in features.items():
        try:
            controller.set(name, entry['on'], allow_conflict=entry['allow_conflict'])
            print(f"{name}: restored {'on' if entry['on'] else 'off'}")
        except Exception as error:
            failures += 1
            print(f'{name}: not restored: {error}', file=sys.stderr)
    return 1 if failures else 0


@dataclass
class State:
    mode: str
    level: str
    detail: str

    @property
    def powered(self):
        return self.level == "hi"

    @property
    def conflict(self):
        return self.mode not in ("ip", "op")


def parse_state(pin, output):
    match = re.search(rf"^\s*{pin}:\s+(\S+).*?\|\s*(hi|lo|--)(?:\s|$)", output, re.M)
    if not match:
        raise ValueError(f"Could not read GPIO{pin}: {output.strip()}")
    mode, level = match.groups()
    return State(mode, level, output.strip())


class Controller:
    def __init__(self, runner=subprocess.run):
        self.runner = runner
        self.pinctrl = shutil.which("pinctrl") or "/usr/bin/pinctrl"

    def run(self, *args):
        result = self.runner([self.pinctrl, *args], capture_output=True, text=True, timeout=3)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "GPIO command failed")
        return result.stdout

    def read(self, name):
        pin = FEATURES[name]
        return parse_state(pin, self.run("get", str(pin)))

    def set(self, name, on, allow_conflict=False):
        before = self.read(name)
        if before.conflict and not allow_conflict:
            raise RuntimeError("Pin is assigned to another function. Review the conflict first.")
        self.run("set", str(FEATURES[name]), "op", "dh" if on else "dl")
        after = self.read(name)
        if after.mode != "op" or after.level != ("hi" if on else "lo"):
            raise RuntimeError("The requested power state did not read back correctly.")
        return after


def gui(settings_path=None):
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QFont
    from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
        QHBoxLayout, QLabel, QPushButton, QFrame, QMessageBox, QSystemTrayIcon, QMenu, QCheckBox)

    icon = QIcon.fromTheme("network-wireless")
    if icon.isNull():
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#126d7d"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(1, 1, 30, 30, 6, 6)
        painter.setPen(QPen(QColor("white"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(5, 5, 22, 22, 35 * 16, 110 * 16)
        painter.drawArc(10, 10, 12, 12, 35 * 16, 110 * 16)
        painter.drawLine(16, 18, 16, 26)
        painter.drawEllipse(14, 16, 4, 4)
        painter.end()
        icon = QIcon(pixmap)

    class Window(QMainWindow):
        def __init__(self):
            super().__init__()
            self.controller = Controller()
            self.boot_settings = BootSettings(settings_path)
            self.boot_checks = {}
            self.boot_reassign = {}
            self.boot_error = None
            try:
                saved_boot = self.boot_settings.load()
            except Exception as error:
                saved_boot = {}
                self.boot_error = str(error)
            self.rows = {}
            self.setWindowTitle("AIO Radio Controls")
            self.setWindowIcon(icon)
            self.setMinimumWidth(470)
            self.resize(540, 560)
            root = QWidget()
            self.setCentralWidget(root)
            layout = QVBoxLayout(root)
            layout.setContentsMargins(20, 18, 20, 18)
            title = QLabel("AIO Radio Controls")
            title.setStyleSheet("font-size: 22px; font-weight: bold")
            layout.addWidget(title)
            subtitle = QLabel("HackerGadgets AIO V2 · Live power status")
            layout.addWidget(subtitle)
            for name, pin in FEATURES.items():
                frame = QFrame()
                frame.setFrameShape(QFrame.Shape.StyledPanel)
                frame_layout = QVBoxLayout(frame)
                row = QHBoxLayout()
                frame_layout.addLayout(row)
                dot = QLabel("●")
                dot.setStyleSheet("font-size: 22px")
                row.addWidget(dot)
                labels = QVBoxLayout()
                heading = QLabel(name)
                heading.setStyleSheet("font-weight: bold; font-size: 15px")
                labels.addWidget(heading)
                status = QLabel("Checking…")
                labels.addWidget(status)
                row.addLayout(labels, 1)
                on = QPushButton("On")
                off = QPushButton("Off")
                for button in (on, off):
                    button.setMinimumSize(60, 36)
                on.clicked.connect(lambda _, n=name: self.change(n, True))
                off.clicked.connect(lambda _, n=name: self.change(n, False))
                row.addWidget(on)
                row.addWidget(off)
                options = QHBoxLayout()
                remember = QCheckBox('Restore on boot')
                reassign = QCheckBox('Allow pin reassignment')
                reassign.setToolTip('Allow boot restoration to replace another function assigned to this GPIO.')
                remember.setChecked(name in saved_boot)
                reassign.setChecked(saved_boot.get(name, {}).get('allow_conflict', False))
                remember.setEnabled(self.boot_error is None)
                reassign.setEnabled(name in saved_boot and self.boot_error is None)
                self.boot_checks[name] = remember
                self.boot_reassign[name] = reassign
                remember.toggled.connect(lambda checked, n=name: self.remember_boot(n, checked))
                reassign.toggled.connect(lambda checked, n=name: self.allow_boot_reassignment(n, checked))
                options.addWidget(remember)
                options.addWidget(reassign)
                options.addStretch()
                frame_layout.addLayout(options)
                layout.addWidget(frame)
                self.rows[name] = (dot, status, on, off, frame)
            footer = QLabel("Restore on boot remembers the last successful On/Off setting.\nRequires the optional boot service (see README).\nStatus shows power, not GPS fix or radio activity.")
            footer.setWordWrap(True)
            layout.addWidget(footer)
            self.note = QLabel("")
            if self.boot_error:
                self.note.setText('Boot settings unavailable: ' + self.boot_error)
            self.note.setWordWrap(True)
            layout.addWidget(self.note)
            self.tray = QSystemTrayIcon(icon, self)
            menu = QMenu()
            menu.addAction("Show controls", self.show_controls)
            menu.addSeparator()
            menu.addAction("Quit", QApplication.instance().quit)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda reason: self.show_controls() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.show()
            self.feature_trays = {}
            for name, letter, color in (("GPS", "G", "#126d7d"),
                    ("LoRa", "L", "#7851a9"), ("SDR", "S", "#2766b0"),
                    ("Internal USB", "U", "#39773d")):
                pixmap = QPixmap(32, 32)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(1, 1, 30, 30, 6, 6)
                painter.setPen(QColor("white"))
                painter.setFont(QFont("Sans", 18, QFont.Weight.Bold))
                painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, letter)
                painter.end()
                tray = QSystemTrayIcon(QIcon(pixmap), self)
                tray.setToolTip(f"{name} · Power on")
                feature_menu = QMenu(self)
                feature_menu.addAction(f"{name} · Power on").setEnabled(False)
                feature_menu.addAction("Show controls", self.show_controls)
                feature_menu.addAction("Turn off", lambda checked=False, n=name: self.change(n, False))
                tray.setContextMenu(feature_menu)
                tray.activated.connect(lambda reason: self.show_controls() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
                self.feature_trays[name] = tray
            self.timer = QTimer(self)
            self.timer.timeout.connect(self.refresh)
            self.timer.start(2000)
            self.refresh()

        def show_controls(self):
            self.showNormal()
            self.raise_()
            self.activateWindow()

        def set_checkbox(self, checkbox, checked):
            previous = checkbox.blockSignals(True)
            checkbox.setChecked(checked)
            checkbox.blockSignals(previous)

        def remember_boot(self, name, enabled):
            try:
                if enabled:
                    state = self.controller.read(name)
                    if state.mode != 'op' or state.level not in ('hi', 'lo'):
                        raise RuntimeError('Choose On or Off first, then enable Restore on boot.')
                    self.boot_settings.set(name, state.powered)
                else:
                    self.boot_settings.remove(name)
                self.boot_reassign[name].setEnabled(enabled)
                self.set_checkbox(self.boot_reassign[name], False)
                self.note.setText(f"{name}: {'last power state will be restored at boot' if enabled else 'left unchanged at boot'}")
            except Exception as error:
                self.set_checkbox(self.boot_checks[name], not enabled)
                QMessageBox.warning(self, 'Could not save boot preference', str(error))

        def allow_boot_reassignment(self, name, enabled):
            try:
                if enabled:
                    result = QMessageBox.question(self, 'Allow pin reassignment at boot?',
                        f"Restoring {name} at boot may replace another function on GPIO{FEATURES[name]} (for example SPI).\nOnly allow this if that interface is not needed.",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                    if result != QMessageBox.StandardButton.Yes:
                        self.set_checkbox(self.boot_reassign[name], False)
                        return
                entry = self.boot_settings.load()[name]
                self.boot_settings.set(name, entry['on'], enabled)
            except Exception as error:
                self.set_checkbox(self.boot_reassign[name], not enabled)
                QMessageBox.warning(self, 'Could not save boot preference', str(error))

        def refresh(self):
            summary = []
            for name, (dot, label, on, off, frame) in self.rows.items():
                try:
                    state = self.controller.read(name)
                    self.feature_trays[name].setVisible(state.mode == "op" and state.powered)
                    frame.setToolTip(state.detail)
                    if state.conflict:
                        text, color = "Pin in use · review before switching", "#b97800"
                    elif state.level == "--":
                        text, color = "Unknown", "#b97800"
                    elif state.mode == "ip":
                        text = ("High" if state.powered else "Low") + " · not configured"
                        color = "#b97800"
                    else:
                        text = "On" if state.powered else "Off"
                        color = "#218539" if state.powered else "#777777"
                    label.setText(text)
                    dot.setStyleSheet(f"font-size: 22px; color: {color}")
                    on.setEnabled(not (state.mode == "op" and state.level == "hi"))
                    off.setEnabled(not (state.mode == "op" and state.level == "lo"))
                    summary.append(f"{name}: {text}")
                except Exception as error:
                    self.feature_trays[name].hide()
                    label.setText("Unavailable")
                    dot.setStyleSheet("font-size: 22px; color: #b32b2b")
                    frame.setToolTip(str(error))
                    on.setEnabled(False)
                    off.setEnabled(False)
                    summary.append(f"{name}: unavailable")
            self.tray.setToolTip("AIO V2\n" + "\n".join(summary))

        def change(self, name, on):
            self.timer.stop()
            try:
                state = self.controller.read(name)
                takeover = False
                if state.conflict:
                    question = QMessageBox(self)
                    question.setWindowTitle("GPIO assignment conflict")
                    question.setIcon(QMessageBox.Icon.Warning)
                    question.setText(f"Switch {name}'s pin to power control?")
                    question.setInformativeText(f"GPIO{FEATURES[name]} is assigned to another function:\n{state.detail}\n\nSwitching it disables that pin's current function until it is reconfigured or the device reboots. Only continue if you are not using that interface.")
                    question.setStandardButtons(QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes)
                    question.setDefaultButton(QMessageBox.StandardButton.Cancel)
                    if question.exec() != QMessageBox.StandardButton.Yes:
                        return
                    takeover = True
                elif not on and (state.powered or state.mode == "ip"):
                    result = QMessageBox.question(self, f"Turn off {name}?", f"Turn off power to {name}?\nClose any app or device using it first.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                    if result != QMessageBox.StandardButton.Yes:
                        return
                self.controller.set(name, on, allow_conflict=takeover)
                self.note.setText(f"{name} turned {'on' if on else 'off'} · verified from GPIO")
                if self.boot_checks[name].isChecked():
                    try:
                        entry = self.boot_settings.load()[name]
                        self.boot_settings.set(name, on, entry['allow_conflict'])
                        self.note.setText(f"{name} turned {'on' if on else 'off'} · also saved for boot")
                    except Exception as error:
                        QMessageBox.warning(self, 'Power changed, boot preference not saved', str(error))
            except Exception as error:
                QMessageBox.warning(self, "Could not change power", str(error))
            finally:
                self.refresh()
                self.timer.start(2000)

        def closeEvent(self, event):
            if self.tray.isSystemTrayAvailable():
                self.hide()
                event.ignore()
            else:
                event.accept()

    app = QApplication.instance()
    window = Window()
    window.show()
    return app.exec()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--status", action="store_true", help="Read GPIO status without changing anything")
    parser.add_argument('--config', type=Path, help='Boot settings file (defaults to the user configuration directory)')
    modes.add_argument('--apply-boot', action='store_true', help='Restore saved power states without opening the GUI')
    modes.add_argument('--boot-status', action='store_true', help='Print saved boot preferences as JSON')
    args = parser.parse_args()
    if args.apply_boot or args.boot_status:
        try:
            settings = BootSettings(args.config)
            if args.boot_status:
                print(json.dumps(settings.load(), indent=2))
                return 0
            return apply_boot(settings)
        except Exception as error:
            print(f'Boot settings: {error}', file=sys.stderr)
            return 1
    if args.status:
        controller = Controller()
        data = {}
        for name, pin in FEATURES.items():
            try:
                state = controller.read(name)
                data[name] = {"gpio": pin, "mode": state.mode, "level": state.level, "conflict": state.conflict}
            except Exception as error:
                data[name] = {"gpio": pin, "error": str(error)}
        print(json.dumps(data, indent=2))
        return int(any("error" in row for row in data.values()))
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    return gui(args.config)


if __name__ == "__main__":
    sys.exit(main())
