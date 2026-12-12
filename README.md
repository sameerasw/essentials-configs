# Essentials Configs

Community configs for [Essentials](https://github.com/sameerasw/essentials), the Android toolbox app. Share how you set up your Island, Duo or status bar icons, and use what others made.

## Use a config

1. Open the [gallery](https://sameerasw.com/essentials/configs) on your phone and pick a config.
2. Tap **Import in Essentials**.
3. Choose the sections you want, then apply.

You can also download a file and import it from the feature's help sheet in the app.

Importing replaces your current settings for those sections, so save your own config first if you want to go back. Needs a version of Essentials with config sharing; the version each config was made with is in its `meta.json`.

## Share yours

1. In Essentials, open the feature's help sheet, tap share, then **Publish to gallery**.
2. Sign in to GitHub if asked, add a title and a screenshot if you like, then publish. To use a GIF, attach it to the issue afterwards.
3. The checks run on their own. Every config is then reviewed by a person before it's added.

You can also use the [form](https://github.com/sameerasw/essentials-configs/issues/new?template=submit-config.yml) with a saved file. To change or remove a config you shared, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Is it safe?

Configs are data, never code. Both this repository and the app accept only a fixed list of settings, each with its own type and range.

- Gestures can only use harmless actions, such as toggling the flashlight or taking a screenshot. Opening apps, freezing apps and changing system settings are not allowed.
- Lists of your installed apps are left out.
- Configs published from the app include your phone model, Android version and screen size, so others can tell if they fit.
- Previews are re-encoded, which removes location and other metadata.

Found a way around this? See [SECURITY.md](SECURITY.md).

## What's inside

| Path | Contents |
| --- | --- |
| `configs/<id>/` | One config: `config.json`, `meta.json` and an optional `preview.webp` |
| `featured.json` | Configs shown first on the website |
| `schema/settings.json` | Allowed settings and actions, exported from the app |
| `scripts/` | Submission processing, and checks |

Maintainer notes are in [docs/maintaining.md](docs/maintaining.md).

## License

Configs and previews are released under [CC0 1.0](configs/LICENSE), so anyone can use and change them. Everything else is under the [MIT License](LICENSE).
