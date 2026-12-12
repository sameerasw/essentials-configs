# Maintaining

## One-time setup

After the first push, create the labels. Submissions are ignored without the `submission` label.

```bash
gh label create submission --repo sameerasw/essentials-configs --color 1D76DB
gh label create report --repo sameerasw/essentials-configs --color D93F0B
```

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

## Take a config down

Delete its folder in `configs` and push. It disappears from the next index build, but stays in Git history and in copies people downloaded.

## Update the allowed settings

`schema/settings.json` is exported from the app, so don't edit it by hand. In the Essentials repository, run the `SharedSchemaExportTest` unit test, copy `app/build/shared-settings.json` over it, then run:

```bash
python3 scripts/validate.py --fix
```

Check the diff before committing. Wait until the app version with the new settings is released, or people will share settings others can't import yet.

## Build the files for the website

```bash
python3 scripts/build_index.py dist
```

This writes `index.json`, plus `<id>.json` and `<id>.webp` for each config. Titles and descriptions are plain text written by strangers, so show them as text, never as HTML or Markdown.
