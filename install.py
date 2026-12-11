#!/usr/bin/env python3
"""Install or uninstall the app for the current user. No packages or GPIO changes."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import sys


def install(prefix, autostart=False, uninstall=False, config_home=None):
    prefix = Path(prefix).expanduser().resolve()
    config_home = Path(config_home or os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    source = Path(__file__).resolve().parent
    app_dir = prefix / "share/uconsole-aio-controls"
    launcher = prefix / "bin/aio-controls"
    desktop = prefix / "share/applications/aio-controls.desktop"
    startup = config_home / "autostart/aio-controls.desktop"
    if uninstall:
        for path in (launcher, desktop, startup, app_dir / "aio_controls.py"):
            path.unlink(missing_ok=True)
        # Remove only our empty directory, preserving any unrecognized files.
        if app_dir.is_dir() and not any(app_dir.iterdir()):
            app_dir.rmdir()
        return
    for path in (app_dir, launcher.parent, desktop.parent):
        path.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "aio_controls.py", app_dir / "aio_controls.py")
    launcher.write_text("#!/bin/sh\nexec " + shlex.quote(sys.executable) + " " + shlex.quote(str(app_dir / "aio_controls.py")) + ' "$@"\n', encoding="utf-8")
    launcher.chmod(0o755)
    # Desktop Entry Exec quoting differs from shell quoting.
    executable = str(launcher).replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$").replace("%", "%%")
    entry = f'''[Desktop Entry]
Type=Application
Name=AIO Radio Controls
Comment=Toggle HackerGadgets AIO V2 power and view live status
Exec="{executable}"
Icon=network-wireless
Terminal=false
Categories=Utility;
StartupNotify=false
'''
    desktop.write_text(entry, encoding="utf-8")
    if autostart:
        startup.parent.mkdir(parents=True, exist_ok=True)
        startup.write_text(entry, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, default=Path.home() / ".local")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--autostart", action="store_true")
    group.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        parser.error("Run this installer as your normal desktop user, without sudo.")
    install(args.prefix, args.autostart, args.uninstall)
    print("Uninstalled AIO Radio Controls." if args.uninstall else f"Installed AIO Radio Controls to {args.prefix}. Open it from your application menu.")


if __name__ == "__main__":
    main()
