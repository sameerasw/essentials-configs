"""Checks every config in the gallery, or a single bundle produced by submission.py."""

import argparse
import json
import sys
from pathlib import Path

import gallery


def fix(folder):
    config, _ = gallery.normalize_config(gallery.parse_json((folder / "config.json").read_bytes()))
    meta = json.loads((folder / "meta.json").read_text("utf-8"))
    has_preview = (folder / "preview.webp").exists()
    meta = gallery.make_meta(
        folder.name,
        meta["title"],
        meta["description"],
        meta["author"],
        meta["addedAt"],
        config,
        has_preview,
        meta.get("updatedAt"),
    )
    (folder / "config.json").write_bytes(gallery.dump_json(config))
    (folder / "meta.json").write_bytes(gallery.dump_json(meta))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=gallery.CONFIGS, help="folder that holds the config folders")
    parser.add_argument("--fix", action="store_true", help="rewrite config.json and meta.json in their cleaned form")
    parser.add_argument("--issue", type=int, help="require exactly one config, made from this issue")
    parser.add_argument("--update", help="require the config to be this existing id instead of one made from the issue")
    parser.add_argument("--author-id", type=int, help="require this GitHub user id as the author")
    args = parser.parse_args()

    folders = sorted(p for p in args.root.iterdir() if p.name not in {"LICENSE", ".DS_Store"})
    failed = False
    for folder in folders:
        try:
            if args.fix:
                fix(folder)
            meta = gallery.check_entry(folder)
            if args.update:
                if meta["id"] != args.update:
                    raise gallery.Invalid("The id is not the config being updated.")
            elif args.issue is not None and not meta["id"].endswith(f"-{args.issue}"):
                raise gallery.Invalid("The id does not belong to this issue.")
            if args.author_id is not None and meta["author"]["id"] != args.author_id:
                raise gallery.Invalid("The author does not match the issue.")
        except gallery.Invalid as error:
            failed = True
            print(f"{folder.name!r}: {error}", file=sys.stderr)
    if args.root == gallery.CONFIGS:
        try:
            gallery.check_featured({folder.name for folder in folders})
        except gallery.Invalid as error:
            failed = True
            print(error, file=sys.stderr)
    if args.issue is not None and len(folders) != 1:
        failed = True
        print("Expected exactly one config.", file=sys.stderr)
    if failed:
        return 1
    print(f"{len(folders)} config(s) are valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
