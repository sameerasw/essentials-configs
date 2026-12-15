"""Shared rules for configs, metadata and previews. Standard library only."""

import json
import math
import os
import re
import struct
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"
FEATURED = ROOT / "featured.json"
SCHEMA = json.loads((ROOT / "schema" / "settings.json").read_text("utf-8"))

GALLERY_URL = "https://sameerasw.com/essentials/configs"
DEFAULT_DUPLICATE_PERCENT = 80
MAX_KEYS = 600
MAX_TITLE = 60
MAX_DESCRIPTION = 500
MAX_PREVIEW_BYTES = 3 * 1024 * 1024
ENTRY_FILES = {"config.json", "meta.json", "preview.webp"}

ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
LOGIN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
VERSION_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,31}")
TIMESTAMP_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
DATE_RE = re.compile(r"\d{4}-\d\d-\d\d")
COLOR_RE = re.compile(r"#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})")
DEVICE_RULES = {
    "brand": re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+()/&'-]{0,39}"),
    "model": re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+()/&'-]{0,39}"),
    "android": re.compile(r"[0-9]{1,2}(?:\.[0-9]{1,2}){0,2}"),
    "screen": re.compile(r"[0-9]{3,5}x[0-9]{3,5}"),
}
SUFFIX_RE = re.compile(SCHEMA["displaySuffix"].strip("^$"))
LINK_RE = re.compile(r"https?:|www\.|\b[a-z0-9-]+\.(?:com|net|org|io|me|gg|app|dev|xyz|link|ly)\b", re.I)
WEBP_CHUNKS = {b"VP8 ", b"VP8L", b"VP8X", b"ANIM", b"ANMF", b"ALPH"}


class Invalid(Exception):
    """A problem that can be shown to the person submitting."""


def parse_json(data):
    if len(data) > SCHEMA["maxBytes"]:
        raise Invalid("The config file is too large.")
    try:
        return json.loads(data.decode("utf-8"), parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise Invalid("The config file is not valid JSON.") from None


def _reject_constant(name):
    raise ValueError(name)


def dump_json(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _number(value, rule):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number):
        return None
    if rule.get("zeroIsAuto") and number == 0:
        return 0.0
    return min(max(number, rule["min"]), rule["max"])


def _clean_value(value, rule):
    kind = rule.get("kind")
    match rule["type"]:
        case "Boolean":
            return value if isinstance(value, bool) else None
        case "Int" | "Long":
            number = _number(value, rule)
            return None if number is None else int(number)
        case "Float":
            return _number(value, rule)
        case "StringSet":
            if not isinstance(value, list):
                return None
            return sorted({v for v in value if isinstance(v, str) and v in rule["options"]})
    if not isinstance(value, str):
        return None
    if kind == "choice":
        return value if value in rule["options"] else None
    if kind == "color":
        ok = COLOR_RE.fullmatch(value) or (rule["allowAuto"] and value == "auto")
        return value if ok else None
    if kind == "list":
        return ",".join(dict.fromkeys(v for v in value.split(",") if v in rule["options"]))
    if kind == "action":
        try:
            name = json.loads(value)["type"]
        except (ValueError, KeyError, TypeError, RecursionError):
            return None
        return SCHEMA["actions"].get(name) if isinstance(name, str) else None
    raise AssertionError(f"Unhandled rule: {rule}")


def _rule_for(key, settings):
    """Returns the rule and the display suffix, if any."""
    base, _, suffix = key.partition("@")
    if base == key:
        return settings.get(key), None
    if not base.startswith(("island_", "duo_")) or not SUFFIX_RE.fullmatch(suffix):
        return None, None
    return settings.get(base), suffix


def clean_device(raw):
    """Keeps only well-formed device details, as they are shown on the website."""
    if not isinstance(raw, dict):
        return None
    device = {
        name: raw[name]
        for name, pattern in DEVICE_RULES.items()
        if isinstance(raw.get(name), str) and pattern.fullmatch(raw[name]) and not LINK_RE.search(raw[name])
    }
    return device or None


def normalize_config(raw):
    """Rebuilds a config from known settings only. Returns it with the number of entries left out."""
    if not isinstance(raw, dict) or raw.get("format") != SCHEMA["format"]:
        raise Invalid("This is not a config exported from Essentials.")
    if type(raw.get("schema")) is not int or not 1 <= raw["schema"] <= SCHEMA["schema"]:
        raise Invalid("This config uses a format version the gallery does not support yet.")
    feature = raw.get("feature")
    if not isinstance(feature, str) or feature not in SCHEMA["features"]:
        raise Invalid("This feature cannot be shared in the gallery.")
    version_name, version_code = raw.get("appVersionName"), raw.get("appVersionCode")
    if not isinstance(version_name, str) or not VERSION_RE.fullmatch(version_name):
        raise Invalid("The app version in the config is not valid.")
    if type(version_code) is not int or not 0 < version_code < 1_000_000:
        raise Invalid("The app version in the config is not valid.")
    data = raw.get("data")
    if not isinstance(data, dict) or len(data) > MAX_KEYS:
        raise Invalid("The config has no settings, or too many.")

    settings = SCHEMA["features"][feature]
    clean, sections, skipped = {}, set(), 0
    for key in sorted(data):
        rule, suffix = _rule_for(key, settings)
        entry = data[key]
        value = _clean_value(entry.get("value"), rule) if rule and isinstance(entry, dict) else None
        if value is None:
            skipped += 1
            continue
        clean[key] = {"type": rule["type"], "value": value}
        sections.add("device" if suffix else rule["section"])
    if not clean:
        raise Invalid("The config has no settings that can be shared.")

    created = raw.get("createdAt")
    device = clean_device(raw.get("device"))
    return {
        "format": SCHEMA["format"],
        "schema": raw["schema"],
        "feature": feature,
        "appVersionName": version_name,
        "appVersionCode": version_code,
        "createdAt": created if isinstance(created, str) and TIMESTAMP_RE.fullmatch(created) else "",
        **({"device": device} if device else {}),
        "sections": sorted(sections),
        "data": clean,
    }, skipped


def clean_text(value, label, limit, required=True):
    """Collapses whitespace and removes invisible or control characters."""
    if not isinstance(value, str):
        raise Invalid(f"{label} is missing.")
    value = unicodedata.normalize("NFC", value)
    value = "".join(" " if c.isspace() else c for c in value if c.isspace() or unicodedata.category(c)[0] != "C" or c == "\u200d")
    value = " ".join(value.split())
    if required and not any(c.isalnum() for c in value):
        raise Invalid(f"{label} is missing.")
    if len(value) > limit:
        raise Invalid(f"{label} is longer than {limit} characters.")
    if LINK_RE.search(value):
        raise Invalid(f"{label} cannot contain links.")
    return value


def make_id(title, issue):
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title).strip("-")[:40].strip("-") or "config"
    return f"{slug}-{issue}"


def make_meta(entry_id, title, description, author, added_at, config, has_preview, updated_at=None):
    displays = {key.split("@")[1] for key in config["data"] if "@" in key}
    return {
        "id": entry_id,
        "title": title,
        "description": description,
        "author": author,
        "addedAt": added_at,
        **({"updatedAt": updated_at} if updated_at else {}),
        "feature": config["feature"],
        "appVersionName": config["appVersionName"],
        "appVersionCode": config["appVersionCode"],
        "settings": len(config["data"]),
        "sections": config["sections"],
        "device": config.get("device"),
        "displays": sorted(displays),
        "preview": "preview.webp" if has_preview else None,
    }


def check_webp(data):
    """Accepts only image data, so nothing can hide in metadata or after the image."""
    if len(data) > MAX_PREVIEW_BYTES:
        raise Invalid("preview.webp is too large.")
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP" or struct.unpack("<I", data[4:8])[0] + 8 != len(data):
        raise Invalid("preview.webp is not a valid WebP image.")
    offset = 12
    while offset < len(data):
        if offset + 8 > len(data):
            raise Invalid("preview.webp is damaged.")
        name, size = struct.unpack("<4sI", data[offset : offset + 8])
        if name not in WEBP_CHUNKS:
            raise Invalid("preview.webp contains metadata. Run it through scripts/preview.py.")
        offset += 8 + size + (size & 1)
    if offset != len(data):
        raise Invalid("preview.webp is damaged.")


def check_entry(folder):
    """Checks one published config folder and returns its metadata."""
    if folder.is_symlink() or not folder.is_dir() or not ID_RE.fullmatch(folder.name) or len(folder.name) > 64:
        raise Invalid("The folder name is not a valid id.")
    files = {}
    for path in folder.iterdir():
        if path.is_symlink() or not path.is_file() or path.name not in ENTRY_FILES:
            raise Invalid("The folder contains an unexpected file.")
        if path.stat().st_size > MAX_PREVIEW_BYTES:
            raise Invalid(f"{path.name} is too large.")
        files[path.name] = path.read_bytes()
    if not {"config.json", "meta.json"} <= files.keys():
        raise Invalid("config.json or meta.json is missing.")

    config, _ = normalize_config(parse_json(files["config.json"]))
    if dump_json(config) != files["config.json"]:
        raise Invalid("config.json is not in its cleaned form. Run scripts/validate.py --fix.")
    if "preview.webp" in files:
        check_webp(files["preview.webp"])

    meta = parse_json(files["meta.json"])
    if not isinstance(meta, dict):
        raise Invalid("meta.json is not valid.")
    author = meta.get("author")
    if (
        not isinstance(author, dict)
        or author.keys() != {"login", "id"}
        or not isinstance(author["login"], str)
        or not LOGIN_RE.fullmatch(author["login"])
        or type(author["id"]) is not int
    ):
        raise Invalid("The author in meta.json is not valid.")
    added_at = meta.get("addedAt")
    if not isinstance(added_at, str) or not DATE_RE.fullmatch(added_at):
        raise Invalid("addedAt in meta.json is not a date.")
    updated_at = meta.get("updatedAt")
    if updated_at is not None and (not isinstance(updated_at, str) or not DATE_RE.fullmatch(updated_at)):
        raise Invalid("updatedAt in meta.json is not a date.")
    expected = make_meta(
        folder.name,
        clean_text(meta.get("title"), "The title", MAX_TITLE),
        clean_text(meta.get("description"), "The description", MAX_DESCRIPTION, required=False),
        author,
        added_at,
        config,
        "preview.webp" in files,
        updated_at,
    )
    if dump_json(expected) != files["meta.json"]:
        raise Invalid("meta.json does not match the config. Run scripts/validate.py --fix.")
    return expected


def similarity(first, second):
    """Percentage of settings with the same value in both configs. Per-screen settings are ignored."""
    a, b = ({k: e["value"] for k, e in c["data"].items() if "@" not in k} for c in (first, second))
    keys = a.keys() | b.keys()
    same = sum(_same_value(a[key], b[key]) for key in a.keys() & b.keys())
    return same * 100 // len(keys) if keys else 0


def _same_value(first, second):
    if isinstance(first, float) or isinstance(second, float):
        return math.isclose(first, second, abs_tol=0.01)
    return first == second


def most_similar(config, entry_id, root=CONFIGS):
    """Returns (percentage, metadata) for the closest other config of the same feature, or None."""
    best = None
    for folder in sorted(root.iterdir()):
        if folder.name == entry_id or not folder.is_dir():
            continue
        other = parse_json((folder / "config.json").read_bytes())
        if other["feature"] != config["feature"]:
            continue
        score = similarity(config, other)
        if best is None or score > best[0]:
            best = score, parse_json((folder / "meta.json").read_bytes())
    return best


def duplicate_percent():
    """The DUPLICATE_PERCENT repository variable, or the default if it's unset or not from 1 to 100."""
    value = os.environ.get("DUPLICATE_PERCENT", "").strip().removesuffix("%")
    if re.fullmatch(r"[0-9]{1,3}", value) and 1 <= int(value) <= 100:
        return int(value)
    return DEFAULT_DUPLICATE_PERCENT


def check_featured(ids):
    """Checks the list of configs shown first, in that order."""
    try:
        featured = parse_json(FEATURED.read_bytes())
    except Invalid:
        raise Invalid('featured.json is not valid JSON. Each id needs quotes, like ["glass-island", "slim-duo"].') from None
    if not isinstance(featured, list) or not all(isinstance(i, str) for i in featured):
        raise Invalid("featured.json must be a list of config ids.")
    if len(set(featured)) != len(featured):
        raise Invalid("featured.json lists a config twice.")
    if missing := [i for i in featured if i not in ids]:
        raise Invalid(f"featured.json lists configs that don't exist: {', '.join(missing)}")
