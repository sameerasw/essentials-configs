"""Sends repository news to Telegram. Standard library only, and never opens images."""

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import gallery
import summarize

FEATURE_NAMES = {"Island": "Island", "Duo": "Duo", "Statusbar icons": "Status bar icons"}
MEDIA = {"telegram.jpg": ("sendPhoto", "photo", "image/jpeg"), "telegram.gif": ("sendAnimation", "animation", "image/gif")}
BRANCH_RE = re.compile(r"submission/\d+")
PULL_RE = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")


def esc(text):
    """Escapes HTML and stops Telegram from tagging people who happen to share a name."""
    return html.escape(str(text), quote=True).replace("@", "@⁠")


def link(url, text):
    return f'<a href="{html.escape(url, quote=True)}">{esc(text)}</a>'


def person(login):
    return link(f"https://github.com/{login.removesuffix('[bot]')}", login)


def button(text, url):
    return {"text": text, "url": url}


def config_details(meta):
    lines = [f"<b>{esc(meta['title'])}</b>", f"by {person(meta['author']['login'])}"]
    if meta["description"]:
        lines += ["", f"<blockquote>{esc(meta['description'])}</blockquote>"]
    lines += ["", f"<b>Feature:</b> {FEATURE_NAMES[meta['feature']]}"]
    if meta["device"]:
        lines.append(f"<b>Device:</b> {esc(summarize.device_text(meta['device']))}")
    lines += [
        f"<b>Settings:</b> {meta['settings']} in {', '.join(meta['sections'])}",
        f"<b>Made with:</b> Essentials {esc(meta['appVersionName'])}",
    ]
    return "\n".join(lines)


def similar_line(similar):
    if not similar:
        return ""
    percent, other = similar
    closest = f"{link(f'{gallery.GALLERY_URL}/{other['id']}', other['title'])}, {percent}% the same"
    if summarize.is_duplicate(similar):
        return f"\n\n⚠️ <b>Possible duplicate</b> of {closest}"
    return f"\n<b>Most similar:</b> {closest}"


def submission_message(meta, repo, pull, issue, similar=None, update=False):
    url = f"https://github.com/{repo}"
    buttons = [button(f"Review PR #{pull}", f"{url}/pull/{pull}"), button(f"Issue #{issue}", f"{url}/issues/{issue}")]
    heading = "🔄 <b>Config update submission</b>" if update else "🎨 <b>New config submission</b>"
    return f"{heading}\n\n{config_details(meta)}{similar_line(similar)}", buttons


def failed_message(issue, repo):
    url = f"https://github.com/{repo}/issues/{issue['number']}"
    text = f"⚠️ <b>Config submission needs changes</b>\n{link(url, issue['title'])} by {person(issue['user']['login'])}"
    return text, [button(f"Issue #{issue['number']}", url)]


def published_message(meta, pull_url, update=False):
    heading, note = ("✨ <b>Config updated</b>", "The new version shows up") if update else ("💜 <b>Config published</b>", "It shows up")
    text = f"{heading}\n\n{config_details(meta)}\n\n{note} in the gallery in a few minutes."
    buttons = [button("Open in gallery", f"{gallery.GALLERY_URL}/{meta['id']}")]
    return text, buttons + ([button("View PR", pull_url)] if pull_url else [])


def is_submission(issue):
    labels = {label["name"] for label in issue["labels"]}
    return "submission" in labels or issue["title"].startswith("[Config]: ")


def event_message(event, repo):
    """Returns the message for an issue or pull request, or None if it's announced elsewhere."""
    action, sender = event["action"], person(event["sender"]["login"])
    if issue := event.get("issue"):
        if is_submission(issue):
            return None
        status = "🟢 New issue" if action == "opened" else "🔴 Closed issue"
        return f"<b>{status}: {esc(repo)}</b>\n{link(issue['html_url'], issue['title'])} by {sender}", []

    pull = event["pull_request"]
    title = link(pull["html_url"], pull["title"])
    same_repo = (pull["head"]["repo"] or {}).get("full_name") == repo
    if same_repo and BRANCH_RE.fullmatch(pull["head"]["ref"]):
        if action == "closed" and not pull["merged"]:
            return f"🚫 <b>Config not added</b>\n{title}, closed by {sender}", []
        return None
    status = "💜 Merged PR" if pull["merged"] else f"🔵 PR {esc(action)}"
    changes = f"<code>(+{pull['additions']:,} -{pull['deletions']:,})</code>"
    return f"<b>{status}: {esc(repo)}</b>\n{title} by {sender}\n{changes}", []


def build_request(text, buttons, media=None):
    """Returns the Telegram method, the request body and its content type."""
    fields = {"chat_id": os.environ["CHAT_ID"], "message_thread_id": os.environ["TOPIC_ID"], "parse_mode": "HTML"}
    if buttons:
        fields["reply_markup"] = json.dumps({"inline_keyboard": [buttons]})
    if not media:
        fields |= {"text": text, "link_preview_options": json.dumps({"is_disabled": True})}
        return "sendMessage", json.dumps(fields).encode(), "application/json"
    method, field, mime = MEDIA[media.name]
    boundary = uuid.uuid4().hex
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in {**fields, "caption": text}.items()
    )
    body += f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{media.name}"\r\n'.encode()
    body += f"Content-Type: {mime}\r\n\r\n".encode() + media.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return method, body, f"multipart/form-data; boundary={boundary}"


def send(text, buttons, media=None):
    method, body, content_type = build_request(text, buttons, media)
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/{method}"
    try:
        urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": content_type}), timeout=60).close()
        return True
    except urllib.error.HTTPError as error:
        print(f"::warning::Telegram refused the message: {error.read(500).decode(errors='replace')}")
    except OSError:
        print("::warning::Telegram couldn't be reached.")
    return False


def find_media(folder):
    return next((path for name in MEDIA if (path := folder / name).is_file() and not path.is_symlink()), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="announce the submission in this folder")
    parser.add_argument("--pull", type=int, help="pull request made for the submission")
    parser.add_argument("--config", help="announce this published config")
    parser.add_argument("--updated", action="store_true", help="the --config was already published and has been replaced")
    parser.add_argument("--media", type=Path, help="folder with the picture and pull request link for --config")
    args = parser.parse_args()
    repo = os.environ["GITHUB_REPOSITORY"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text("utf-8"))
    media = None

    if args.config:
        if not gallery.ID_RE.fullmatch(args.config):
            sys.exit("That is not a config id.")
        link_file = args.media / "pull.txt" if args.media else None
        pull_url = link_file.read_text("utf-8").strip() if link_file and link_file.is_file() else ""
        message = published_message(
            gallery.check_entry(gallery.CONFIGS / args.config), pull_url if PULL_RE.fullmatch(pull_url) else None, args.updated
        )
        media = find_media(args.media) if args.media else None
    elif args.pull:
        (folder,) = (args.bundle / "configs").iterdir()
        meta = gallery.check_entry(folder)
        similar = gallery.most_similar(gallery.parse_json((folder / "config.json").read_bytes()), meta["id"])
        result = json.loads((args.bundle / "result.json").read_text("utf-8"))
        message = submission_message(meta, repo, args.pull, event["issue"]["number"], similar, bool(result.get("update")))
        media = find_media(args.bundle)
    elif args.bundle:
        message = failed_message(event["issue"], repo)
    else:
        message = event_message(event, repo)

    if not message:
        print("Nothing to announce.")
    elif not os.environ.get("BOT_TOKEN"):
        print("::notice::TELEGRAM_BOT_TOKEN is not set, so nothing was sent.")
    elif not ((media and send(*message, media)) or send(*message)):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
