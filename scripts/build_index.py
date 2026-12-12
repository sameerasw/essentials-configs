"""Builds the static files the website and app read: index.json, configs and previews."""

import argparse
import shutil
from pathlib import Path

import gallery


def build(out, root=gallery.CONFIGS):
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    for folder in (p for p in root.iterdir() if p.name not in {"LICENSE", ".DS_Store"}):
        meta = gallery.check_entry(folder)
        shutil.copyfile(folder / "config.json", out / f"{folder.name}.json")
        if meta["preview"]:
            shutil.copyfile(folder / "preview.webp", out / f"{folder.name}.webp")
        entries.append({**meta, "config": f"{folder.name}.json", "preview": meta["preview"] and f"{folder.name}.webp"})
    entries.sort(key=lambda e: e["id"])
    entries.sort(key=lambda e: e["addedAt"], reverse=True)
    (out / "index.json").write_bytes(gallery.dump_json({"version": 1, "configs": entries}))
    return len(entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    print(f"Wrote {build(parser.parse_args().out)} config(s).")
