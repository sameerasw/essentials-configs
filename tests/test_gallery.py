import base64
import gzip
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from PIL import Image

import gallery
import notify
import preview
import submission
import summarize

CONFIG_URL = "https://github.com/user-attachments/files/123/island.essentials.json"
IMAGE_URL = "https://github.com/user-attachments/assets/00000000-0000-0000-0000-000000000000"


def config(settings, feature="Island", **extra):
    entries = {key: {"type": "x", "value": value} for key, value in settings.items()}
    base = {"format": "essentials-config", "schema": 1, "feature": feature, "appVersionName": "22.1", "appVersionCode": 76}
    return {**base, "createdAt": "2026-01-01T00:00:00Z", "data": entries, **extra}


def values(data, feature="Island"):
    clean, skipped = gallery.normalize_config(config(data, feature))
    return {key: entry["value"] for key, entry in clean["data"].items()}, skipped


def picture(kind, **options):
    out = io.BytesIO()
    frames = [Image.new("RGB", (1200, 800), color) for color in ("red", "green", "blue")]
    if kind == "GIF":
        frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=80)
    else:
        frames[0].save(out, kind, **options)
    return out.getvalue()


def issue(title="Calm: Island!", description="Nice and quiet", config_text=f"[island.json]({CONFIG_URL})", image="_No response_"):
    body = f"### Title\n\n{title}\n\n### Description\n\n{description}\n\n### Config file\n\n{config_text}\n\n### Preview\n\n{image}\n\n### Before you submit\n\n- [x] ok"
    return {"number": 12, "body": body, "created_at": "2026-12-12T10:00:00Z", "user": {"login": "someone", "id": 5}}


class ConfigTest(unittest.TestCase):
    def test_numbers_are_clamped(self):
        clean, _ = values({"island_camera_size": 1e300, "island_peek_width": 0, "island_max_items": 99})
        self.assertEqual(clean, {"island_camera_size": 2.0, "island_peek_width": 0.0, "island_max_items": 6})

    def test_unknown_private_and_mistyped_settings_are_left_out(self):
        clean, skipped = values(
            {
                "island_show_media": True,
                "island_enabled": True,
                "island_providers_hidden": '["com.example"]',
                "island_show_calls": "true",
                "island_camera_size": True,
                "island_camera_size@evil": 1,
                "island_made_up": 1,
            }
        )
        self.assertEqual((clean, skipped), ({"island_show_media": True}, 6))

    def test_package_names_are_removed_from_lists(self):
        clean, _ = values({"island_priority_order": "media,provider:com.example,time"})
        self.assertEqual(clean["island_priority_order"], "media,time")

    def test_only_harmless_actions_are_kept(self):
        shell = json.dumps({"type": "CustomSettings", "entries": [{"key": "x", "value": "1;id"}]})
        clean, skipped = values({"duo_tap_action": '{"type":"ToggleFlashlight","extra":1}', "duo_long_press_action": shell}, "Duo")
        self.assertEqual((clean, skipped), ({"duo_tap_action": '{"type":"ToggleFlashlight"}'}, 1))

    def test_display_settings(self):
        clean, _ = gallery.normalize_config(config({"island_camera_size@1080x2400@portrait": 1.5}))
        self.assertEqual(clean["sections"], ["device"])

    def test_device_details(self):
        device = {"brand": "Google", "model": "Pixel 9 Pro", "android": "17", "screen": "960x2142", "serial": "123"}
        clean, _ = gallery.normalize_config(config({"island_show_media": True}, device=device))
        self.assertEqual(clean["device"], {k: v for k, v in device.items() if k != "serial"})
        for bad in (None, [], {"model": "<b>"}, {"model": "spam.com"}, {"android": 17}, {"screen": "big"}, {"brand": "x" * 41}):
            clean, _ = gallery.normalize_config(config({"island_show_media": True}, device=bad))
            self.assertNotIn("device", clean)

    def test_bad_files_are_rejected(self):
        for data in (b"", b"[", b"[" * 100_000, b'{"a":NaN}', b"\xff", b" " * 300_000, b"1" * 5000):
            with self.assertRaises(gallery.Invalid):
                gallery.normalize_config(gallery.parse_json(data))
        for extra in ({"feature": "DIY"}, {"feature": []}, {"schema": 2}, {"schema": True}, {"data": {}}, {"appVersionName": "<b>"}):
            with self.assertRaises(gallery.Invalid):
                gallery.normalize_config(config({"island_show_media": True}, **extra))

    def test_huge_integers_do_not_crash(self):
        with self.assertRaises(gallery.Invalid):
            gallery.normalize_config(config({"island_camera_size": 10**4000}))

    def test_ids(self):
        self.assertEqual(gallery.make_id("../Café  Island/", 7), "cafe-island-7")
        self.assertEqual(gallery.make_id("ස්තූතියි", 7), "config-7")

    def test_text(self):
        self.assertEqual(gallery.clean_text(" a‮\n b\x00 ", "T", 60), "a b")
        for bad in ("", "​", "x" * 61, "see https://example", "visit spam.com"):
            with self.assertRaises(gallery.Invalid):
                gallery.clean_text(bad, "T", 60)


class SimilarityTest(unittest.TestCase):
    SETTINGS = {
        "island_show_media": True,
        "island_show_calls": True,
        "island_camera_size": 1.5,
        "island_max_items": 3,
    }

    def clean(self, **changes):
        return gallery.normalize_config(config({**self.SETTINGS, **changes}))[0]

    def test_percentage(self):
        same = self.clean(island_camera_size=1.501, **{"island_camera_size@1080x2400@portrait": 1.0})
        self.assertEqual(gallery.similarity(self.clean(), same), 100)
        self.assertEqual(gallery.similarity(self.clean(), self.clean(island_show_media=False)), 75)

    def test_threshold_comes_from_the_variable(self):
        for value, expected in (("", 80), ("95", 95), (" 70% ", 70), ("0", 80), ("101", 80), ("high", 80)):
            with mock.patch.dict(os.environ, {"DUPLICATE_PERCENT": value}):
                self.assertEqual(gallery.duplicate_percent(), expected, value)

    def test_closest_config_is_found_and_flagged(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for name, value in (("far-1", self.clean(island_show_media=False)), ("twin-2", self.clean()), ("mine-3", self.clean())):
            (root / name).mkdir()
            (root / name / "config.json").write_bytes(gallery.dump_json(value))
            (root / name / "meta.json").write_bytes(gallery.dump_json({"id": name, "title": "@team"}))
        similar = gallery.most_similar(self.clean(), "mine-3", root)
        self.assertEqual((similar[0], similar[1]["id"]), (100, "twin-2"))
        meta = {"feature": "Island", "sections": [], "preview": None}
        self.assertIn("possible duplicate", summarize.labels_for(meta, similar))
        self.assertNotIn("possible duplicate", summarize.labels_for(meta, (79, similar[1])))
        self.assertNotIn("@team", notify.similar_line(similar))
        self.assertIsNone(gallery.most_similar({"feature": "Duo", "data": {}}, "x", root))


class PreviewTest(unittest.TestCase):
    def test_metadata_is_removed(self):
        exif = Image.Exif()
        exif[0x010E] = "secret place"
        data = picture("JPEG", exif=exif)
        self.assertIn(b"secret place", data)
        self.assertNotIn(b"secret place", preview.convert(data))

    def test_gif_stays_animated(self):
        with Image.open(io.BytesIO(preview.convert(picture("GIF")))) as image:
            self.assertEqual((image.format, image.n_frames, max(image.size)), ("WEBP", 3, 640))

    def test_other_files_are_rejected(self):
        for data in (b"", b"<svg/>", picture("BMP")):
            with self.assertRaises(gallery.Invalid):
                preview.convert(data)

    def test_hidden_data_is_rejected(self):
        with self.assertRaises(gallery.Invalid):
            gallery.check_webp(preview.convert(picture("PNG")) + b"PK")


class SubmissionTest(unittest.TestCase):
    def run_issue(self, issue, files):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        out = Path(folder.name)
        return submission.process(issue, out, fetch=lambda url, limit, label: files[url]), out

    def test_valid_submission(self):
        files = {CONFIG_URL: json.dumps(config({"duo_tap_action": '{"type":"ToggleMute"}', "duo_enabled": True}, "Duo", device={"brand": "Google", "model": "Pixel 9", "android": "17"})).encode(), IMAGE_URL: picture("PNG")}
        result, out = self.run_issue(issue(title="Hi @team <b>", image=f'<img src="{IMAGE_URL}" />'), files)
        self.assertEqual(result, {"ok": True, "errors": [], "skipped": 1})
        folder = out / "configs" / "hi-team-b-12"
        meta = gallery.check_entry(folder)
        self.assertEqual((meta["author"], meta["preview"]), ({"login": "someone", "id": 5}, "preview.webp"))
        body = summarize.pull_request(folder, 12, "o/r", "submission/12", 1)
        self.assertNotIn("@team", body)
        self.assertNotIn("<b>", body)
        self.assertIn("`duo_tap_action` runs `ToggleMute`", body)
        self.assertIn("- Device: Google Pixel 9, Android 17", body)
        self.assertEqual(summarize.labels_for(meta), {"duo", "has preview"})

    def test_app_submission(self):
        def embed(data):
            code = base64.urlsafe_b64encode(gzip.compress(data)).decode().rstrip("=")
            return f"Included by the app.\n\n<!-- essentials1:{code} -->"

        valid, image = embed(json.dumps(config({"island_show_media": True})).encode()), embed(picture("PNG"))
        result, out = self.run_issue(issue(config_text=valid, image=image), {})
        self.assertEqual(result, {"ok": True, "errors": [], "skipped": 0})
        self.assertTrue(next((out / "configs").iterdir()).joinpath("preview.webp").exists())

        result, out = self.run_issue(issue(config_text=valid, image=f"{image}\n![gif]({IMAGE_URL})"), {IMAGE_URL: picture("GIF")})
        with Image.open(next((out / "configs").iterdir()) / "preview.webp") as uploaded:
            self.assertEqual(uploaded.n_frames, 3)

        for bad in (valid[:-12] + " -->", "<!-- essentials1:AAAA -->", valid + valid, embed(b" " * 20_000_000)):
            result, _ = self.run_issue(issue(config_text=bad), {})
            self.assertFalse(result["ok"])

    def test_errors_are_collected(self):
        result, out = self.run_issue(issue(title="_No response_", config_text="http://evil.example/x.json"), {})
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["errors"]), 2)
        self.assertFalse((out / "configs").exists())
        self.assertIn("Edit the issue", summarize.comment(result))

    def test_redirects_stay_on_github_storage(self):
        handler = submission.StorageRedirects()
        for url in ("http://objects.githubusercontent.com/x", "https://evil.com/", "https://githubusercontent.com.evil.com/"):
            with self.assertRaises(gallery.Invalid):
                handler.redirect_request(None, None, 302, "", {}, url)

    def test_published_entry_must_be_clean(self):
        _, out = self.run_issue(issue(), {CONFIG_URL: json.dumps(config({"island_show_media": True})).encode()})
        folder = next((out / "configs").iterdir())
        (folder / "run.sh").write_text("id")
        with self.assertRaises(gallery.Invalid):
            gallery.check_entry(folder)


class NotifyTest(unittest.TestCase):
    REPO = "sameerasw/essentials-configs"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)

    def bundle(self, image, **options):
        files = {CONFIG_URL: json.dumps(config({"island_show_media": True})).encode(), IMAGE_URL: image}
        submission.process(issue(image=IMAGE_URL, **options), self.out, fetch=lambda url, limit, label: files[url])
        return gallery.check_entry(next((self.out / "configs").iterdir()))

    def pull(self, action="closed", merged=True, ref="submission/12", owner=REPO):
        head = {"ref": ref, "repo": {"full_name": owner}}
        pull = {"html_url": "https://github.com/x/pull/13", "title": "Add <x>", "merged": merged, "additions": 1200, "deletions": 3}
        return {"action": action, "sender": {"login": "sameerasw"}, "pull_request": {**pull, "head": head}}

    def test_submission_message(self):
        meta = self.bundle(picture("PNG"), title="Hi @team <b>", description="A & B")
        text, buttons = notify.submission_message(meta, self.REPO, 13, 12)
        self.assertNotIn("@team", text)
        self.assertIn("&lt;b&gt;", text)
        self.assertIn("<blockquote>A &amp; B</blockquote>", text)
        self.assertEqual(buttons[0]["url"], f"https://github.com/{self.REPO}/pull/13")

    def test_longest_caption_fits(self):
        meta = self.bundle(picture("PNG"), title="T" * 60, description="d" * 500)
        meta["device"] = {"brand": "b" * 40, "model": "m" * 40, "android": "17", "screen": "10000x10000"}
        meta["author"]["login"] = "a" * 39
        meta["sections"] = ["device", "interactions", "placement", "plugins", "timing", "visuals"]
        similar = 100, {"id": "x" * 64, "title": "T" * 60}
        for text, _ in (notify.submission_message(meta, self.REPO, 13, 12, similar), notify.published_message(meta, None)):
            self.assertLessEqual(len(notify.re.sub(r"<[^>]+>", "", text)), 1024)

    def test_pictures(self):
        for kind, name, frames in (("PNG", "telegram.jpg", 1), ("GIF", "telegram.gif", 3)):
            made, data = preview.for_telegram(preview.convert(picture(kind)))
            with Image.open(io.BytesIO(data)) as image:
                self.assertEqual((made, getattr(image, "n_frames", 1)), (name, frames))

    def test_events(self):
        def text(event):
            message = notify.event_message(event, self.REPO)
            return message and message[0]

        self.assertIsNone(text(self.pull()))
        self.assertIn("Config not added", text(self.pull(merged=False)))
        self.assertIsNone(text(self.pull("opened", merged=False)))
        self.assertIn("Merged PR", text(self.pull(owner="someone/fork")))
        self.assertIn("PR opened", text(self.pull("opened", merged=False, ref="fix")))
        base = {"html_url": "https://github.com/x/issues/1", "labels": []}
        event = {"action": "opened", "sender": {"login": "a"}, "issue": {**base, "title": "Bug <1>"}}
        self.assertIn("Bug &lt;1&gt;", text(event))
        event["issue"] = {**base, "title": "[Config]: Mine"}
        self.assertIsNone(text(event))


if __name__ == "__main__":
    unittest.main()
