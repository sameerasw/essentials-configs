"""Turns a submission issue into a gallery entry.

Reads the issue from the GitHub event file and treats everything in it as untrusted. Writes
result.json and, when the submission is valid, configs/<id>/ into the output folder.
"""

import argparse
import base64
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

import gallery

TITLE, DESCRIPTION, CONFIG, PREVIEW = "Title", "Description", "Config file", "Preview"
ATTACHMENT_RE = re.compile(
    r"https://github\.com/user-attachments/(?:assets/[0-9a-f-]{36}|files/\d{1,20}/[A-Za-z0-9._%-]{1,200})"
)
EMBEDDED_RE = re.compile(r"<!-- essentials1:([A-Za-z0-9_-]{1,65536}) -->")
STORAGE_RE = re.compile(r"(?:[a-z0-9-]+\.githubusercontent\.com|github-production-[a-z0-9-]+\.s3(?:\.[a-z0-9-]+)?\.amazonaws\.com)")


def parse_form(body):
    """Splits the issue form into its sections. The first one wins if a heading is repeated."""
    sections, current = {}, None
    for line in (body or "").replace("\r\n", "\n").split("\n"):
        heading = line[4:].strip() if line.startswith("### ") else None
        if heading is not None:
            known = heading in (TITLE, DESCRIPTION, CONFIG, PREVIEW) and heading not in sections
            current = sections.setdefault(heading, []) if known else None
        elif current is not None:
            current.append(line)
    text = {name: "\n".join(lines).strip() for name, lines in sections.items()}
    return {name: "" if value == "_No response_" else value for name, value in text.items()}


def embedded(code, limit, label):
    """Unpacks a file the app put in the issue: gzip in URL-safe Base64, without padding."""
    try:
        unpacker = zlib.decompressobj(wbits=31)
        data = unpacker.decompress(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)), limit + 1)
    except (ValueError, zlib.error):
        raise gallery.Invalid(f"The {label.lower()} is damaged. Please publish from the app again.") from None
    if len(data) > limit:
        raise gallery.Invalid(f"The {label.lower()} is too large.")
    if not unpacker.eof or unpacker.unused_data:
        raise gallery.Invalid(f"The {label.lower()} is damaged. Please publish from the app again.")
    return data


def read_file(text, limit, label, required, fetch):
    """Returns the uploaded file, or the one from the app if nothing was uploaded."""
    urls = list(dict.fromkeys(ATTACHMENT_RE.findall(text)))
    codes = EMBEDDED_RE.findall(text)
    if len(urls) == 1:
        return fetch(urls[0], limit, label)
    if not urls and len(codes) == 1:
        return embedded(codes[0], limit, label)
    if not text and not required:
        return None
    raise gallery.Invalid(f"Please upload exactly one file under {label}.")


class StorageRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urlsplit(newurl)
        if target.scheme != "https" or target.port or not STORAGE_RE.fullmatch(target.hostname or ""):
            raise gallery.Invalid("An attachment points somewhere unexpected.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, limit, label):
    request = urllib.request.Request(url, headers={"User-Agent": "config-gallery"})
    try:
        with urllib.request.build_opener(StorageRedirects).open(request, timeout=30) as response:
            data = response.read(limit + 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise gallery.Invalid(f"The file under {label} could not be downloaded. Please upload it again.") from None
    if len(data) > limit:
        raise gallery.Invalid(f"The file under {label} is too large.")
    return data


def process(issue, out, fetch=download):
    import preview

    form = parse_form(issue["body"])
    errors, config, skipped, image = [], None, 0, None

    def attempt(step):
        try:
            return step()
        except gallery.Invalid as error:
            errors.append(str(error))

    title = attempt(lambda: gallery.clean_text(form.get(TITLE), "The title", gallery.MAX_TITLE))
    description = attempt(
        lambda: gallery.clean_text(form.get(DESCRIPTION, ""), "The description", gallery.MAX_DESCRIPTION, required=False)
    )

    def read_config():
        data = read_file(form.get(CONFIG, ""), gallery.SCHEMA["maxBytes"], CONFIG, True, fetch)
        return gallery.normalize_config(gallery.parse_json(data))

    def read_preview():
        data = read_file(form.get(PREVIEW, ""), preview.MAX_SOURCE_BYTES, PREVIEW, False, fetch)
        return preview.convert(data) if data else None

    if parsed := attempt(read_config):
        config, skipped = parsed
    image = attempt(read_preview)
    if errors:
        return {"ok": False, "errors": errors, "skipped": 0}

    entry_id = gallery.make_id(title, issue["number"])
    author = {"login": issue["user"]["login"], "id": issue["user"]["id"]}
    folder = out / "configs" / entry_id
    folder.mkdir(parents=True)
    if image:
        (folder / "preview.webp").write_bytes(image)
        name, picture = preview.for_telegram(image)
        (out / name).write_bytes(picture)
    meta = gallery.make_meta(entry_id, title, description, author, issue["created_at"][:10], config, bool(image))
    (folder / "config.json").write_bytes(gallery.dump_json(config))
    (folder / "meta.json").write_bytes(gallery.dump_json(meta))
    gallery.check_entry(folder)
    return {"ok": True, "errors": [], "skipped": skipped}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event", type=Path, help="GitHub event file")
    parser.add_argument("out", type=Path, help="empty output folder")
    args = parser.parse_args()
    issue = json.loads(args.event.read_text("utf-8"))["issue"]
    args.out.mkdir(parents=True, exist_ok=True)
    result = process(issue, args.out)
    (args.out / "result.json").write_bytes(gallery.dump_json(result))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
