# Contributing

## Share a config

Publish from the app, or use the [Share a config](https://github.com/sameerasw/essentials-configs/issues/new?template=submit-config.yml) form. You don't need to open a pull request; one is created for you. If a check fails, edit the issue and it runs again.

Please:

- share something you made, with a title and description that say what it does
- keep names, messages, locations and other personal details out of the preview
- keep it suitable for everyone

Device-specific placement only fits screens with the same resolution, so leave the device section out unless it matters.

## Change or remove your config

- **Change:** share the new version with the form and mention the old one in the description. A maintainer removes the old one when yours is merged.
- **Remove:** open a [report](https://github.com/sameerasw/essentials-configs/issues/new?template=report-config.yml) and choose "Please remove my config". Copies people already downloaded can't be taken back.

## Work on the scripts

Python 3.13 is used in CI.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/validate.py
```

Only `scripts/preview.py` needs Pillow. Everything else uses the standard library.
