"""Writes the pull request body and issue comment for a submission."""

import argparse
import json
import os
import re
from pathlib import Path

import gallery


def plain(text):
    """Keeps text inert in Markdown: no mentions, links, HTML or formatting."""
    return re.sub(r"([\\`*_{}\[\]()#+!|<>~@:&])", lambda m: f"&#{ord(m.group())};", text)


def action_names(config):
    rules = gallery.SCHEMA["features"][config["feature"]]
    return [
        (key, json.loads(entry["value"])["type"])
        for key, entry in config["data"].items()
        if rules[key.partition("@")[0]].get("kind") == "action"
    ]


def pull_request(folder, issue, repo, branch, skipped):
    meta = json.loads((folder / "meta.json").read_text("utf-8"))
    config = json.loads((folder / "config.json").read_text("utf-8"))
    lines = [
        f"Closes #{issue}",
        "",
        f"**{plain(meta['title'])}** by {plain(meta['author']['login'])}",
        "",
        plain(meta["description"]) or "No description.",
        "",
        f"- Feature: {meta['feature']}",
        f"- Made with: {plain(meta['appVersionName'])}",
        f"- Settings: {len(config['data'])} in {', '.join(meta['sections'])}",
        f"- Left out as not shareable: {skipped}",
    ]
    if meta["displays"]:
        lines.append(f"- Screens: {', '.join(meta['displays'])}")
    for key, name in action_names(config):
        lines.append(f"- Gesture: `{key}` runs `{name}`")
    if meta["preview"]:
        lines += ["", f"![Preview](https://raw.githubusercontent.com/{repo}/{branch}/configs/{meta['id']}/preview.webp)"]
    lines += ["", "Please check the title, description and preview by eye before merging."]
    return "\n".join(lines) + "\n"


def comment(result):
    if result.get("ok") is True:
        text = "Thanks! This config passed the checks and is waiting for review."
        skipped = result.get("skipped")
        if type(skipped) is int and skipped > 0:
            text += f"\n\n{skipped} setting(s) were left out because they can't be shared."
        return text + "\n"
    errors = result.get("errors")
    errors = [plain(e)[:300] for e in errors if isinstance(e, str)][:10] if isinstance(errors, list) else []
    lines = ["This submission couldn't be added yet:", "", *(f"- {e}" for e in errors or ["Something went wrong."])]
    return "\n".join([*lines, "", "Edit the issue to fix it, and the checks will run again."]) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--branch", required=True)
    args = parser.parse_args()
    result = json.loads((args.bundle / "result.json").read_text("utf-8"))
    ok = result.get("ok") is True
    skipped = result.get("skipped")
    (args.bundle / "comment.md").write_text(comment(result), "utf-8")
    outputs = [f"ok={'true' if ok else 'false'}"]
    if ok:
        (folder,) = (args.bundle / "configs").iterdir()
        gallery.check_entry(folder)
        body = pull_request(folder, args.issue, args.repo, args.branch, skipped if type(skipped) is int else 0)
        (args.bundle / "pull.md").write_text(body, "utf-8")
        outputs.append(f"id={folder.name}")
    if path := os.environ.get("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as file:
            file.write("\n".join(outputs) + "\n")


if __name__ == "__main__":
    main()
