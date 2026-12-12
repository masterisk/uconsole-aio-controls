# Contributing

Open an issue for bugs or feature ideas, or send a pull request with a focused change.

For hardware issues, include your AIO revision, compute module, OS, desktop panel, Python/PyQt6 versions, and the relevant `aio-controls --status` output. Do not post credentials or private GPS data.

Run `python3 -m unittest discover -s tests -v` before submitting. Tests must simulate GPIO access; CI must never need real hardware. Keep GUI startup and status queries read-only. Preserve readback verification, alternate-function conflict checks, and explicit confirmation before replacing a pin's function.

New board revisions must use explicitly documented mappings rather than guessing. Do not install packages or start radio services as a side effect of opening the app. Keep boot restoration opt-in, reject malformed configurations before writing GPIOs, preserve the conflict guard unless that feature has explicit saved authorization, and never apply settings as a side effect of installing its service.
