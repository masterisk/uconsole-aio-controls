# uConsole AIO Controls

A small desktop and tray app for switching the power rails on a **HackerGadgets uConsole AIO V2** extension board.

Control GPS, LoRa, RTL-SDR, and the internal USB port from one window. Each enabled feature also gets a separate tray icon: **G**, **L**, **S**, or **U**. Click an icon to open the controls, or right-click it to turn that feature off.

## Requirements

- HackerGadgets **AIO V2** board (not V1).
- Linux on a Raspberry Pi Compute Module, with `pinctrl` installed.
- Python 3.10 or newer and PyQt6.
- A desktop with a system tray. Tested on a CM4 uConsole running Debian Trixie with labwc and wf-panel-pi.
- Permission to access GPIO. Raspberry Pi OS normally grants this to the `gpio` group.

## Install

On a Debian/Raspberry Pi OS system, install the GUI dependency if needed:

```sh
sudo apt install python3-pyqt6
```

Clone the project and install it for your own user, without sudo:

```sh
git clone https://github.com/masterisk/uconsole-aio-controls.git
cd uconsole-aio-controls
python3 install.py
```

Open **AIO Radio Controls** from your application menu, or run:

```sh
~/.local/bin/aio-controls
```

You can also run `python3 aio_controls.py` directly from the source directory.

Optional: start the app automatically at desktop login:

```sh
python3 install.py --autostart
```

To remove the installed app, launcher, and autostart entry:

```sh
python3 install.py --uninstall
```

Do not run the GUI as root. If GPIO access is denied, check membership with `id`; an administrator can add your account to `gpio` using `sudo usermod -aG gpio "$USER"`. Log out and back in after changing group membership.

## Status and controls

The app reads the GPIO state every two seconds and verifies each write by reading it back. Opening or closing the app does not switch any power rails.

| Indicator | Meaning |
| --- | --- |
| Green / On | GPIO is configured as an output and driven high |
| Gray / Off | GPIO is configured as an output and driven low |
| Amber / Not configured | GPIO is an input; its observed level is shown |
| Amber / Pin in use | GPIO is assigned to another hardware function |
| Amber / Unknown | GPIO did not report a definite high/low level |
| Red / Unavailable | Reading the GPIO failed |

A separate feature icon is shown **only** for a confirmed output-high state. Icons are hidden on off, unconfigured, conflicting, or unreadable pins. Hover over the main app icon for a summary. Closing the window keeps the app in the tray; choose **Quit** from the main tray menu to exit. Without a tray, closing the window exits the app.

Power status is not proof of device health, a GPS fix, LoRa connectivity, or SDR reception. Enabling LoRa power does not start Meshtastic or transmit anything. The tool does not install radio software, change services, or save power states across reboots.

Read-only status is also available without importing Qt:

```sh
aio-controls --status
```

## GPIO mapping and conflicts

These are BCM GPIO numbers, **not** physical header pin numbers:

| Feature | BCM GPIO | Enabled |
| --- | --- | --- |
| GPS | 27 | Output high |
| LoRa | 16 | Output high |
| SDR | 7 | Output high |
| Internal USB | 23 | Output high |

The app uses `pinctrl set PIN op dh` or `pinctrl set PIN op dl`, following the [manufacturer's AIO V2 setup guide](https://hackergadgets.com/pages/hackergadgets-uconsole-rtl-sdr-lora-gps-rtc-usb-hub-all-in-one-extension-board-setup-guide). The manufacturer also maintains [aiov2_ctl](https://github.com/hackergadgets/aiov2_ctl), a more extensive control utility. This project is a separate, focused implementation and is not affiliated with HackerGadgets.

Some images configure GPIO7 as `SPI4_SCLK`. The app flags alternate-function assignments and asks before taking the pin over. Doing so interrupts that pin's existing function until reconfigured or rebooted. Cancel if you use that SPI interface. The app does not edit device-tree overlays to resolve conflicts.

Turning off a rail disconnects its hardware. Close any app or USB device using it before switching it off. Avoid running multiple control utilities simultaneously, since GPIO ownership is not exclusive and another utility or driver can change the pin.

## Development

```sh
python3 -m unittest discover -s tests -v
```

The tests use simulated GPIO responses and do not write real pins. GUI tests use Qt's offscreen backend and are skipped if PyQt6 is unavailable. GitHub Actions runs both the controller and GUI tests with PyQt6 installed.

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE).
