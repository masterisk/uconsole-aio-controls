#!/usr/bin/python3
"""Small HackerGadgets AIO V2 power control, using the vendor GPIO mapping.

GUI: python3 aio_controls.py
Read-only CLI: python3 aio_controls.py --status
No boot changes, service changes, or elevated helper required (gpio group).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass

FEATURES = {"GPS": 27, "LoRa": 16, "SDR": 7, "Internal USB": 23}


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


def gui():
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QFont
    from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
        QHBoxLayout, QLabel, QPushButton, QFrame, QMessageBox, QSystemTrayIcon, QMenu)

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
            self.rows = {}
            self.setWindowTitle("AIO Radio Controls")
            self.setWindowIcon(icon)
            self.setMinimumWidth(470)
            self.resize(500, 430)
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
                row = QHBoxLayout(frame)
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
                layout.addWidget(frame)
                self.rows[name] = (dot, status, on, off, frame)
            footer = QLabel("Changes apply now. Boot settings stay unchanged.\nStatus shows the power-enable signal, not GPS fix or radio activity.")
            footer.setWordWrap(True)
            layout.addWidget(footer)
            self.note = QLabel("")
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
    parser.add_argument("--status", action="store_true", help="Read GPIO status without changing anything")
    args = parser.parse_args()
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
    return gui()


if __name__ == "__main__":
    sys.exit(main())
