"""Re-encodes an image or GIF as WebP without metadata."""

import argparse
import io
from pathlib import Path

from PIL import Image, ImageOps

import gallery

MAX_SOURCE_BYTES = 10 * 1024 * 1024
MAX_SOURCE_PIXELS = 40_000_000
MAX_FRAMES = 300
STILL_SIDE = 1440
ANIMATED_SIDES = (640, 480)
MAX_TELEGRAM_GIF_BYTES = 20 * 1024 * 1024
QUALITIES = (82, 65, 50)

Image.MAX_IMAGE_PIXELS = MAX_SOURCE_PIXELS


def _frame(image, side):
    image = image.convert("RGBA")
    image.thumbnail((side, side), Image.Resampling.LANCZOS)
    copy = Image.new("RGBA", image.size)
    copy.paste(image)
    return copy


def _encode(frames, durations, quality):
    out = io.BytesIO()
    if len(frames) == 1:
        frames[0].save(out, "WEBP", quality=quality, method=6)
    else:
        frames[0].save(
            out, "WEBP", save_all=True, append_images=frames[1:], duration=durations, loop=0, quality=quality, method=4
        )
    return out.getvalue()


def convert(data):
    if len(data) > MAX_SOURCE_BYTES:
        raise gallery.Invalid("The preview is larger than 10 MB.")
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP", "GIF"]) as source:
            if source.width * source.height > MAX_SOURCE_PIXELS:
                raise gallery.Invalid("The preview resolution is too high.")
            count = getattr(source, "n_frames", 1)
            if count > MAX_FRAMES:
                raise gallery.Invalid(f"The preview has more than {MAX_FRAMES} frames. Please trim it.")
            for side in (STILL_SIDE,) if count == 1 else ANIMATED_SIDES:
                frames, durations = [], []
                for index in range(count):
                    source.seek(index)
                    source.load()
                    durations.append(min(max(int(source.info.get("duration") or 100), 20), 10_000))
                    frames.append(_frame(ImageOps.exif_transpose(source) if count == 1 else source, side))
                for quality in QUALITIES:
                    result = _encode(frames, durations, quality)
                    if len(result) <= gallery.MAX_PREVIEW_BYTES:
                        gallery.check_webp(result)
                        return result
    except gallery.Invalid:
        raise
    except Image.DecompressionBombError:
        raise gallery.Invalid("The preview resolution is too high.") from None
    except Exception:
        raise gallery.Invalid("The preview is not a readable PNG, JPG, WebP or GIF.") from None
    raise gallery.Invalid("The preview is still too large after compression. Please shorten it or make it smaller.")


def for_telegram(data):
    """Returns a converted preview as a JPG, or as a GIF if it moves, with its file name."""
    with Image.open(io.BytesIO(data), formats=["WEBP"]) as source:
        frames, durations = [], []
        for index in range(getattr(source, "n_frames", 1)):
            source.seek(index)
            source.load()
            image = source.convert("RGBA")
            frames.append(Image.alpha_composite(Image.new("RGBA", image.size, "black"), image).convert("RGB"))
            durations.append(source.info.get("duration") or 100)
    out = io.BytesIO()
    if len(frames) > 1:
        frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=durations, loop=0)
        if out.tell() <= MAX_TELEGRAM_GIF_BYTES:
            return "telegram.gif", out.getvalue()
        out = io.BytesIO()
    frames[0].save(out, "JPEG", quality=90)
    return "telegram.jpg", out.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path, help="usually configs/<id>/preview.webp")
    parser.add_argument("--telegram", action="store_true", help="write a picture for Telegram into the target folder")
    args = parser.parse_args()
    if args.telegram:
        name, picture = for_telegram(args.source.read_bytes())
        (args.target / name).write_bytes(picture)
    else:
        args.target.write_bytes(convert(args.source.read_bytes()))
