# Maintaining

## One-time setup

The workflow uses these labels: `submission`, `report`, `island`, `duo`, `status bar`, `device specific`, `has preview` and `needs changes`. Keep their names, or update `scripts/summarize.py`.

It also sets the `Config` issue type if your account has one, and the report form uses `Report`. Issue types are shared by all your repositories. Pull requests can't have types, so they get the labels.

Allow the workflow to open pull requests, while keeping its default access read-only:

```bash
gh api -X PUT repos/sameerasw/essentials-configs/actions/permissions/workflow -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true
```

Turn on private vulnerability reporting, which SECURITY.md links to:

```bash
gh api -X PUT repos/sameerasw/essentials-configs/private-vulnerability-reporting
```

## Review a submission

The checks cover the settings. Read the title and description, look at the preview, and check the gestures listed in the pull request. Merging publishes the config and closes the issue.

GitHub doesn't run the Validate workflow on pull requests opened by another workflow. Submissions are checked before the pull request exists, and again on `main` after merging.

To reject a submission, close both the pull request and the issue.

## Feature a config

Add its id to [`featured.json`](../featured.json). Featured configs come first on the website, in the order listed. The rest follow, newest first.

```json
["glass-island", "slim-duo"]
```

## Take a config down

Delete its folder in `configs`, remove its id from `featured.json` if it's there, and push. It disappears from the website after the next build, but stays in Git history and in copies people downloaded.

## Update the allowed settings

`schema/settings.json` is exported from the app, so don't edit it by hand. In the Essentials repository, run the `SharedSchemaExportTest` unit test, copy `app/build/shared-settings.json` over it, then run:

```bash
python3 scripts/validate.py --fix
```

Check the diff before committing. Wait until the app version with the new settings is released, or people will share settings others can't import yet.

## Publish to the website

[sameerasw.com/essentials/configs](https://sameerasw.com/essentials/configs) copies the configs from `main` each time it builds. The Validate workflow starts that build after every push to `main`, through a Cloudflare deploy hook.

To set it up, open the `sameerasw-com` Worker in the Cloudflare dashboard, go to **Settings > Builds > Deploy Hooks** and create a hook for `main`. Save its URL as a secret; the command asks for the value:

```bash
gh secret set SITE_DEPLOY_HOOK --repo sameerasw/essentials-configs
```

Anyone with the URL can start builds, so keep it private. It can't change the site or read anything.

Titles and descriptions are plain text written by strangers, so show them as text, never as HTML or Markdown.
