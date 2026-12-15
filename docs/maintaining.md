# Maintaining

## One-time setup

The workflow uses these labels: `submission`, `report`, `island`, `duo`, `status bar`, `device specific`, `has preview`, `possible duplicate` and `needs changes`. Keep their names, or update `scripts/summarize.py`.

It also sets the `Config` issue type if your account has one, and the report form uses `Report`. Issue types are shared by all your repositories. Pull requests can't have types, so they get the labels.

Allow the workflow to open pull requests, while keeping its default access read-only:

```bash
gh api -X PUT repos/sameerasw/essentials-configs/actions/permissions/workflow -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true
```

Turn on private vulnerability reporting, which SECURITY.md links to:

```bash
gh api -X PUT repos/sameerasw/essentials-configs/private-vulnerability-reporting
```

## Telegram messages

New submissions, published configs, other issues and pull requests are announced in the same Telegram topic as Essentials. Submissions come with their picture and a button to the pull request. Add the bot token; the command asks for the value:

```bash
gh secret set TELEGRAM_BOT_TOKEN --repo sameerasw/essentials-configs
```

`TELEGRAM_CHAT_ID` and `TELEGRAM_TOPIC_ID` are optional secrets for sending to another chat. Without the token, nothing is sent and everything else still works.

Pull requests from forks aren't announced, because GitHub doesn't give them the token. Configs they add are still announced once merged.

To try it, announce a config that's already published:

```bash
gh workflow run notify.yml --repo sameerasw/essentials-configs -f config=sameera-s-duo-config-6
```

## Changes to main

The `Checks must pass` ruleset blocks anything on `main` that hasn't passed the `validate` check, for everyone. Commits can't be pushed straight to `main`, so make changes on a branch and open a pull request. If the `validate` job is renamed, update the ruleset too, or nothing can be merged.

## Review a submission

The checks cover the settings. Read the title and description, look at the preview, and check the gestures listed in the pull request. Merging publishes the config and closes the issue.

Each submission is compared with the published configs for the same feature, and the pull request names the closest one. At 80% or more, or whatever the `DUPLICATE_PERCENT` repository variable says, it gets a warning and the `possible duplicate` label. Nothing is blocked. The percentage is the share of settings with the same value, ignoring per-screen ones. Open submissions aren't compared with each other.

To change the threshold, set a number from 1 to 100. It applies from the next submission, with no commit needed:

```bash
gh variable set DUPLICATE_PERCENT --repo sameerasw/essentials-configs --body 85
```

The Submission workflow starts the `validate` check on each submission branch, so merge once it passes. GitHub may still offer **Approve workflows to run** on the pull request, which you can ignore: it holds the duplicate runs for pull requests opened by another workflow.

Updates from the app have an `Updates config` section in the issue with the id of an existing config. Only its author can update it: the pull request replaces the folder, keeps the original `addedAt`, adds `updatedAt`, and keeps the old preview unless a new one is sent. Once merged, the update is announced as `Config updated`.

To reject a submission, close both the pull request and the issue.

## Feature a config

Add its id to [`featured.json`](../featured.json). Featured configs come first on the website, in the order listed. The rest follow, newest first.

```json
["glass-island", "slim-duo"]
```

## Take a config down

Delete its folder in `configs`, remove its id from `featured.json` if it's there, and merge the change. It disappears from the website after the next build, but stays in Git history and in copies people downloaded.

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
