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

If you installed the optional boot service below, remove that separately first.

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

Power status is not proof of device health, a GPS fix, LoRa connectivity, or SDR reception. Enabling LoRa power does not start Meshtastic or transmit anything. The app does not install radio software or start radio services.

## Restore power settings after reboot

Ordinary `pinctrl` writes are temporary: the firmware and Linux drivers configure pins again at boot. Starting the GUI at login alone does not restore them.

To enable optional restoration **before login**, update this checkout and install the app as your normal user:

```sh
git pull --ff-only
python3 install.py
sudo python3 install_boot_service.py --user "$USER"
```

The last command installs and enables `uconsole-aio-boot.service`. It does **not** switch GPIOs immediately or reboot the device. The service runs once at boot as your desktop account with GPIO permissions; the GUI and boot process do not run as root. Only one account's preferences are selected for this machine-wide service.

In the app, choose **On** or **Off** for a feature, then check **Restore on boot**. The current verified state is saved; subsequent successful On/Off changes update that saved state automatically. Uncheck it to leave that feature alone on future boots. Unconfigured features and features without a saved preference are untouched.

The settings are stored in `~/.config/uconsole-aio-controls/boot.json`, or under `XDG_CONFIG_HOME` if set. If using a custom configuration directory, pass the same file to the service installer:

```sh
sudo python3 install_boot_service.py --user "$USER" --config "${XDG_CONFIG_HOME:-$HOME/.config}/uconsole-aio-controls/boot.json"
```

The configuration file must be accessible at boot; encrypted homes unlocked only at login are not supported by this method. Updating the GUI does not automatically update the service's separate code copy: rerun the service-install command after upgrading the app.

Pins assigned to another function are skipped by default, and the failure is recorded in the journal. For example, GPIO7 may return to `SPI4_SCLK` at reboot. If you want SDR power restored in that situation, enable **Allow pin reassignment** for SDR and accept its confirmation. This explicitly permits that GPIO's other function to be replaced at boot; leave it unchecked if you need that interface. Live conflict confirmations do not automatically authorize future boot takeovers.

Inspect saved preferences or service results:

```sh
aio-controls --boot-status
systemctl status uconsole-aio-boot.service
journalctl -u uconsole-aio-boot.service -b
```

The service applies saved settings once; it does not continuously enforce them against other programs or drivers. A failure on one feature is reported while the remaining saved features are attempted. Invalid settings are rejected before any pin is changed. No saved settings means no GPIO writes.

To disable and remove boot restoration:

```sh
sudo python3 install_boot_service.py --uninstall
```

This removes the service and its code copy, retaining your saved preferences and current power states. You can remove the user app separately with `python3 install.py --uninstall`. The service uses systemd's [oneshot service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html) and [User/SupplementaryGroups](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html) settings.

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
