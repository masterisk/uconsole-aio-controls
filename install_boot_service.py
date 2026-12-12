#!/usr/bin/env python3
"""Install the optional boot-restore service. Enabling it does not apply GPIOs now."""
import argparse
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile

SERVICE = 'uconsole-aio-boot.service'
MARKER = '# Managed by uconsole-aio-controls'
LIBRARY = Path('/usr/local/lib/uconsole-aio-controls')
UNITS = Path('/etc/systemd/system')


def unit_text(user, config):
    if not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_.-]*\$?', user) or user == 'root':
        raise ValueError('Choose a normal local desktop account.')
    config = PurePosixPath(config)
    if not config.is_absolute() or any(character in str(config) for character in '\r\n\0'):
        raise ValueError('The configuration file must have an absolute, single-line path.')
    quoted = str(config).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$')
    return f'''{MARKER}
[Unit]
Description=Restore saved HackerGadgets AIO V2 power settings
Wants=systemd-udev-settle.service
After=local-fs.target systemd-udev-settle.service
Before=display-manager.service

[Service]
Type=oneshot
User={user}
SupplementaryGroups=gpio
Environment=PATH=/usr/bin:/bin
ExecStart=/usr/bin/python3 /usr/local/lib/uconsole-aio-controls/aio_controls.py --apply-boot --config "{quoted}"
RemainAfterExit=yes
TimeoutStartSec=45
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
'''


def atomic_write(path, content):
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f'Refusing to replace a symbolic link: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = stream.name
            stream.write(content)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def manage(user=None, config=None, uninstall=False, library=LIBRARY, units=UNITS, runner=subprocess.run):
    library, units = Path(library), Path(units)
    unit = units / SERVICE
    script = library / 'aio_controls.py'
    if library.is_symlink() or unit.is_symlink() or script.is_symlink():
        raise ValueError('Refusing to modify a symbolic-link installation.')
    if unit.exists() and not unit.read_text().startswith(MARKER + '\n'):
        raise ValueError(f'{unit} is not managed by this project; nothing changed.')
    if uninstall:
        if unit.exists():
            runner(['systemctl', 'disable', '--now', SERVICE], check=True)
            unit.unlink()
        script.unlink(missing_ok=True)
        if library.is_dir() and not any(library.iterdir()):
            library.rmdir()
        runner(['systemctl', 'daemon-reload'], check=True)
        return
    text = unit_text(user, config)
    source = Path(__file__).resolve().parent / 'aio_controls.py'
    atomic_write(script, source.read_text(encoding='utf-8'))
    atomic_write(unit, text)
    runner(['systemctl', 'daemon-reload'], check=True)
    # Do not use --now: installing support must not change live power states.
    runner(['systemctl', 'enable', SERVICE], check=True)


def main():
    import pwd
    import grp
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user', default=os.environ.get('SUDO_USER'), help='Desktop account that owns the saved preferences')
    parser.add_argument('--config', type=Path, help='Custom boot.json path, if XDG_CONFIG_HOME is customized')
    parser.add_argument('--uninstall', action='store_true')
    parser.add_argument('--print', action='store_true', dest='print_only', help='Print the proposed unit without installing it')
    args = parser.parse_args()
    if not args.print_only and os.geteuid() != 0:
        parser.error('Use sudo for this one-time service installation/removal. Run the GUI without sudo.')
    if args.uninstall:
        if args.print_only:
            parser.error('--print cannot be combined with --uninstall')
        manage(uninstall=True)
        print('Boot restoration disabled and removed. Saved preferences and live GPIO states are unchanged.')
        return
    if not args.user:
        parser.error('Specify the desktop account with --user.')
    account = pwd.getpwnam(args.user)
    if account.pw_uid == 0:
        parser.error('The boot service must run as a normal desktop user, not root.')
    gpio = grp.getgrnam('gpio')
    if gpio.gr_gid not in os.getgrouplist(account.pw_name, account.pw_gid):
        parser.error(f'{account.pw_name} must belong to the gpio group first.')
    config = args.config or Path(account.pw_dir) / '.config/uconsole-aio-controls/boot.json'
    if args.print_only:
        print(unit_text(account.pw_name, config))
        return
    if not shutil.which('pinctrl') or not shutil.which('systemctl'):
        parser.error('This feature requires pinctrl and systemd.')
    manage(account.pw_name, config)
    print('Boot restoration enabled for the next boot. No GPIO states were changed now.')


if __name__ == '__main__':
    main()
