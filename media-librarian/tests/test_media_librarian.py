"""Unit tests for the media-librarian script (stdlib unittest only).

Run from the project root with:  python3 -m unittest discover -s tests -v
"""

import importlib.machinery
import importlib.util
import io
import json
import os
import shlex
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = PROJECT_ROOT / "media-librarian"


def load_module():
    """Load the extension-less executable script as a Python module."""
    loader = importlib.machinery.SourceFileLoader("media_librarian", str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    # Register before execution so dataclasses (and similar helpers) can find
    # the module through sys.modules while the class body is processed.
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


ml = load_module()


def run_cli(*argv):
    """Run ml.main(argv) capturing stdout/stderr; returns (code, out, err)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = ml.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def run_cli_json(*argv):
    """Run the CLI with --json appended and parse the JSON stdout."""
    code, out, err = run_cli(*argv, "--json")
    try:
        data = json.loads(out)
    except json.JSONDecodeError as exc:  # pragma: no cover - failure aid
        raise AssertionError(f"stdout was not valid JSON: {exc}\n{out!r}\n{err!r}")
    return code, data, err


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ml-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def make(self, rel, content=b"x"):
        """Create a file below the temp dir and return its absolute path."""
        path = Path(self.tmp) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return str(path)

    def mkdir(self, rel):
        path = Path(self.tmp) / rel
        path.mkdir(parents=True, exist_ok=True)
        return str(path)


# ---------------------------------------------------------------------------
# Discovery and matching
# ---------------------------------------------------------------------------


class DiscoveryTests(TempDirTestCase):
    def test_video_discovery_all_extensions_recursive(self):
        expected_rel = [
            "a.mkv",
            "b.MP4",  # extension matching is case-insensitive
            "e.webm",
            "f.m4v",
            "g.ts",
            "h.flv",
            "nested/c.avi",
            "nested/deep/d.mov",
        ]
        for rel in expected_rel:
            self.make(rel, b"video")
        # Non-video files and an empty directory must be ignored.
        for rel in ["notes.txt", "poster.jpg", "movie.nfo", "archive.mkv.bak"]:
            self.make(rel, b"not a video")
        self.mkdir("empty_dir")

        root = self.tmp
        code, data, err = run_cli_json("scan", root)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["errors"], [])
        found = sorted(v["path"] for v in data["videos"])
        self.assertEqual(found, sorted(str(Path(root) / r) for r in expected_rel))
        self.assertEqual(data["summary"]["video_count"], len(expected_rel))
        self.assertEqual(data["missing_subtitles"], found)
        self.assertEqual(data["mismatched_subtitles"], [])
        self.assertEqual(data["summary"]["subtitle_count"], 0)

    def test_subtitle_matching_variants(self):
        movie = self.make("Movie.mkv")
        movie_subs = [
            self.make("Movie.srt"),
            self.make("Movie.en.srt"),
            self.make("Movie.forced.ass"),
            self.make("Movie.zh-Hans.vtt"),
            self.make("Movie.en.forced.ssa"),
            self.make("Movie.en.sub"),
        ]
        show = self.make("Show.mp4")
        show_subs = [self.make("Show.en.sub"), self.make("Show.en.forced.ssa")]
        trailer = self.make("Trailer.mkv")
        trailer_subs = [self.make("Trailer2.srt")]  # prefix rule: starts with stem
        # Files that must NOT be matched to any video.
        self.make("Movie.srt.bak")
        self.make("Movie.txt")
        self.make("unrelated.srt")

        code, data, err = run_cli_json("scan", self.tmp)
        self.assertEqual(code, 0, err)
        by_path = {v["path"]: v for v in data["videos"]}

        self.assertEqual(set(by_path), {movie, show, trailer})
        self.assertEqual(set(by_path[movie]["subtitles"]), set(movie_subs))
        self.assertEqual(by_path[movie]["subtitle_count"], 6)
        self.assertTrue(by_path[movie]["has_subtitle"])
        self.assertEqual(set(by_path[show]["subtitles"]), set(show_subs))
        self.assertEqual(by_path[show]["subtitle_count"], 2)
        self.assertEqual(set(by_path[trailer]["subtitles"]), set(trailer_subs))
        self.assertEqual(by_path[trailer]["subtitle_count"], 1)

        # Only "unrelated.srt" is unmatched.
        self.assertEqual(data["mismatched_subtitles"], [str(Path(self.tmp) / "unrelated.srt")])
        self.assertEqual(data["missing_subtitles"], [])
        # 6 + 2 + 1 matched subtitle files, plus unrelated.srt = 10 total.
        self.assertEqual(data["summary"]["subtitle_count"], 10)
        self.assertEqual(data["summary"]["matched_subtitle_count"], 9)

    def test_missing_subtitle_detection(self):
        has = self.make("Has.mkv")
        self.make("Has.en.srt")
        no_sub = self.make("NoSub.mp4")
        also_no = self.make("AlsoNo.mkv")
        lonely = self.make("nested/Lonely.webm")

        code, data, err = run_cli_json("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["missing_subtitles"], sorted([no_sub, also_no, lonely]))
        self.assertEqual(data["summary"]["video_count"], 4)
        self.assertEqual(data["summary"]["with_subtitles"], 1)
        self.assertEqual(data["summary"]["without_subtitles"], 3)
        by_path = {v["path"]: v for v in data["videos"]}
        self.assertTrue(by_path[has]["has_subtitle"])
        self.assertFalse(by_path[no_sub]["has_subtitle"])
        self.assertEqual(by_path[no_sub]["subtitle_count"], 0)

        # Human readable output lists every missing video.
        code, out, err = run_cli("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("Videos: 4 (with subtitles: 1, without subtitles: 3)", out)
        self.assertIn("Videos missing subtitles (3):", out)
        self.assertIn(f"  - {no_sub}", out)
        self.assertIn(f"  - {also_no}", out)
        self.assertIn(f"  - {lonely}", out)

    def test_mismatched_subtitle_report(self):
        movie = self.make("Movie.mkv")
        matched = self.make("Movie.en.srt")
        orphan_root = self.make("Other.en.srt")
        orphan_nested = self.make("nested/Random.vtt")

        code, data, err = run_cli_json("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["missing_subtitles"], [])
        self.assertEqual(data["mismatched_subtitles"], sorted([orphan_root, orphan_nested]))
        self.assertEqual(data["summary"]["unmatched_subtitle_count"], 2)
        self.assertEqual(data["summary"]["matched_subtitle_count"], 1)
        self.assertEqual(data["summary"]["subtitle_count"], 3)
        by_path = {v["path"]: v for v in data["videos"]}
        self.assertEqual(by_path[movie]["subtitles"], [matched])

        code, out, err = run_cli("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("Potential naming mismatches", out)
        self.assertIn(f"  - {orphan_root}", out)
        self.assertIn(f"  - {orphan_nested}", out)

    def test_single_video_file_root_uses_sibling_subtitles_but_no_false_mismatch(self):
        movie = self.make("Movie.mkv")
        movie_sub = self.make("Movie.en.srt")
        self.make("Other.mkv")
        self.make("Other.srt")
        self.make("Orphan.srt")

        code, data, err = run_cli_json("scan", movie)
        self.assertEqual(code, 0, err)
        self.assertEqual([v["path"] for v in data["videos"]], [movie])
        self.assertEqual(data["videos"][0]["subtitles"], [movie_sub])
        self.assertEqual(data["missing_subtitles"], [])
        # The directory was not fully scanned, so sibling subtitles must not
        # be reported as mismatches.
        self.assertEqual(data["mismatched_subtitles"], [])

        # A subtitle passed directly is reported as unmatched when alone.
        code, data, err = run_cli_json("scan", str(Path(self.tmp) / "Orphan.srt"))
        self.assertEqual(code, 0, err)
        self.assertEqual(data["videos"], [])
        self.assertEqual(data["mismatched_subtitles"], [str(Path(self.tmp) / "Orphan.srt")])

    def test_duplicate_candidates_and_odd_names(self):
        movie_mkv = self.make("Movie.mkv")
        movie_mp4 = self.make("Movie.mp4")
        copy_odd = self.make("Movie - Copy.mkv")
        numbered_odd = self.make("Movie (1).mkv")
        upper_odd = self.make("UPPER.MKV")
        fine = self.make("Fine.mkv")
        fine_sub_odd = self.make("Fine.en.SRT")
        year_movie = self.make("Year (2020).mkv")
        self.make("Year (2020).srt")  # release-year parentheses are not "odd"
        self.make("Movie.srt")  # matches Movie.mkv and Movie.mp4

        code, data, err = run_cli_json("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["duplicate_candidates"], [[movie_mkv, movie_mp4]])
        self.assertEqual(data["summary"]["duplicate_group_count"], 1)
        self.assertEqual(
            data["odd_names"],
            sorted([copy_odd, numbered_odd, upper_odd, fine_sub_odd]),
        )
        self.assertNotIn(fine, data["odd_names"])
        self.assertNotIn(year_movie, data["odd_names"])
        self.assertNotIn(movie_mp4, data["odd_names"])
        # Fine.mkv has Fine.en.SRT, so only the three odd movie copies are missing.
        self.assertEqual(data["missing_subtitles"], sorted([copy_odd, numbered_odd, upper_odd]))
        by_path = {v["path"]: v for v in data["videos"]}
        self.assertEqual(by_path[fine]["subtitles"], [fine_sub_odd])

        code, out, err = run_cli("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("Possible duplicate videos (1 group(s)):", out)
        self.assertIn(f"  - {movie_mkv} | {movie_mp4}", out)
        self.assertIn("Oddly named files (4):", out)

    def test_empty_directory(self):
        code, data, err = run_cli_json("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["videos"], [])
        self.assertEqual(data["missing_subtitles"], [])
        self.assertEqual(data["summary"]["video_count"], 0)
        self.assertEqual(data["errors"], [])

        code, out, err = run_cli("scan", self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("No video files found.", out)


# ---------------------------------------------------------------------------
# JSON output
# ---------------------------------------------------------------------------


class JsonOutputTests(TempDirTestCase):
    def test_json_output_is_structured_and_unicode_safe(self):
        video = self.make("Amélie (2001) [1080p] café.mkv", b"0123456789")
        sub = self.make("Amélie (2001) [1080p] café.en.srt", b"sub")
        self.make("No Sub 日本語.mkv", b"abc")

        code, out, err = run_cli("scan", self.tmp, "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)

        # Stdout must be pure JSON: no human report text mixed in.
        self.assertNotIn("Videos:", out)
        self.assertNotIn("Scanned", out)

        expected_keys = {
            "version",
            "roots",
            "summary",
            "videos",
            "missing_subtitles",
            "mismatched_subtitles",
            "duplicate_candidates",
            "odd_names",
            "index",
            "fetch",
            "errors",
        }
        self.assertEqual(set(data), expected_keys)
        self.assertEqual(data["version"], ml.__version__)
        self.assertEqual(data["roots"], [self.tmp])
        self.assertIsNone(data["index"])
        self.assertIsNone(data["fetch"])
        self.assertEqual(data["errors"], [])

        by_path = {v["path"]: v for v in data["videos"]}
        self.assertEqual(by_path[video]["subtitles"], [sub])
        self.assertEqual(by_path[video]["size"], 10)
        self.assertIsInstance(by_path[video]["mtime"], float)
        self.assertIsInstance(by_path[video]["has_subtitle"], bool)
        self.assertTrue(by_path[video]["has_subtitle"])
        self.assertEqual(
            data["missing_subtitles"], [str(Path(self.tmp) / "No Sub 日本語.mkv")]
        )

        # The direct JSON encoding keeps unicode file names readable.
        self.assertIn("Amélie", out)

    def test_missing_path_is_reported_and_json_still_valid(self):
        video = self.make("ok.mkv")
        missing_path = str(Path(self.tmp) / "does-not-exist")

        code, data, err = run_cli_json("scan", missing_path, self.tmp)
        self.assertEqual(code, 1)
        self.assertEqual([v["path"] for v in data["videos"]], [video])
        self.assertTrue(any("does not exist" in e for e in data["errors"]), data["errors"])
        self.assertIn("Errors (1):", err)
        self.assertIn("does not exist", err)

    def test_non_media_file_root_is_an_error(self):
        notes = self.make("notes.txt")
        code, data, err = run_cli_json("scan", notes)
        self.assertEqual(code, 1)
        self.assertEqual(data["videos"], [])
        self.assertTrue(any("not a video or subtitle file" in e for e in data["errors"]))


# ---------------------------------------------------------------------------
# SQLite index
# ---------------------------------------------------------------------------


EXPECTED_COLUMNS = [
    ("path", "TEXT", 1),
    ("video_size", "INTEGER", 0),
    ("video_mtime", "REAL", 0),
    ("has_subtitle", "INTEGER", 0),
    ("subtitle_count", "INTEGER", 0),
    ("updated_at", "REAL", 0),
]


class IndexTests(TempDirTestCase):
    def _rows(self, db):
        conn = sqlite3.connect(db)
        try:
            return {
                row[0]: row[1:]
                for row in conn.execute(
                    "SELECT path, video_size, video_mtime, has_subtitle, "
                    "subtitle_count, updated_at FROM media"
                )
            }
        finally:
            conn.close()

    def test_index_creation_upsert_and_stale_removal(self):
        a = self.make("A.mkv", b"a" * 100)
        b = self.make("B.mp4", b"b" * 200)
        c = self.make("C d.mkv", b"c" * 50)
        self.make("C d.srt", b"sub")
        self.make("A.en.srt", b"sub")  # gives A one subtitle as well
        db = str(Path(self.tmp) / "dbdir" / "nested" / "index.db")  # parent auto-created

        start = time.time()
        code, data, err = run_cli_json("scan", self.tmp, "--index", db)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["index"]["path"], os.path.abspath(db))
        self.assertEqual(data["index"]["upserted"], 3)
        self.assertEqual(data["index"]["removed_stale"], 0)

        # Schema matches the required definition exactly.
        conn = sqlite3.connect(db)
        try:
            info = conn.execute("PRAGMA table_info(media)").fetchall()
        finally:
            conn.close()
        self.assertEqual([(r[1], r[2], r[5]) for r in info], EXPECTED_COLUMNS)

        rows = self._rows(db)
        self.assertEqual(set(rows), {a, b, c})
        size, mtime, has_sub, sub_count, updated_at = rows[a]
        self.assertEqual(size, 100)
        self.assertAlmostEqual(mtime, os.path.getmtime(a), places=3)
        self.assertEqual((has_sub, sub_count), (1, 1))
        self.assertIsInstance(updated_at, float)
        self.assertGreaterEqual(updated_at, start - 1)
        self.assertLessEqual(updated_at, time.time() + 1)
        self.assertEqual(rows[b][:4], (200, os.path.getmtime(b), 0, 0))
        self.assertEqual(rows[c][2:4], (1, 1))

        first_updated = rows[c][4]

        # Second scan: add a new video, delete B from disk, rerun index.
        time.sleep(0.01)
        d = self.make("D.avi", b"d" * 10)
        os.remove(b)
        code, data, err = run_cli_json("scan", self.tmp, "--index", db)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["index"]["upserted"], 3)
        self.assertEqual(data["index"]["removed_stale"], 1)

        rows = self._rows(db)
        self.assertEqual(set(rows), {a, c, d})
        self.assertEqual(rows[a][2:4], (1, 1))  # unchanged data still updated
        self.assertEqual(rows[d][2:4], (0, 0))
        self.assertGreater(rows[c][4], first_updated)
        self.assertGreater(rows[a][4], first_updated)

        # Human readable output mentions the index summary.
        code, out, err = run_cli("scan", self.tmp, "--index", db)
        self.assertEqual(code, 0, err)
        self.assertIn("SQLite index:", out)
        self.assertIn("upserted 3 video(s), removed 0 stale", out)

    def test_index_keeps_existing_rows_outside_scanned_root(self):
        lib = self.mkdir("lib")
        other = self.mkdir("other")
        in_lib = self.make("lib/InLib.mkv")
        in_other = self.make("other/InOther.mkv")
        db = str(Path(self.tmp) / "media.db")

        # Index both directories first.
        code, data, err = run_cli_json("scan", lib, other, "--index", db)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["index"]["upserted"], 2)
        self.assertEqual(set(self._rows(db)), {in_lib, in_other})

        # Scan only lib: the row for the still-existing file in other is kept.
        code, data, err = run_cli_json("scan", lib, "--index", db)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["index"]["upserted"], 1)
        self.assertEqual(data["index"]["removed_stale"], 0)
        self.assertEqual(set(self._rows(db)), {in_lib, in_other})

        # Once the outside file is really gone and other is scanned, it goes.
        os.remove(in_other)
        code, data, err = run_cli_json("scan", other, "--index", db)
        self.assertEqual(code, 0, err)
        self.assertEqual(data["index"]["removed_stale"], 1)
        self.assertEqual(set(self._rows(db)), {in_lib})

    def test_index_path_that_is_a_directory_is_an_error(self):
        self.make("movie.mkv")
        code, data, err = run_cli_json("scan", self.tmp, "--index", self.tmp)
        self.assertEqual(code, 1)
        self.assertIsNone(data["index"])
        self.assertTrue(any("cannot update index" in e for e in data["errors"]))
        # The scan report itself is still emitted.
        self.assertEqual(data["summary"]["video_count"], 1)


# ---------------------------------------------------------------------------
# Fetching through subliminal (dry run and mocked execution)
# ---------------------------------------------------------------------------


class FetchTests(TempDirTestCase):
    def setUp(self):
        super().setUp()
        # Missing-subtitle videos sorted by path: "Café: two.mp4" then "No Sub.mkv".
        self.video_a = self.make("Café: two.mp4")
        self.video_b = self.make("No Sub.mkv")
        self.video_has = self.make("Has.mkv")
        self.make("Has.en.srt")

    def test_fetch_dry_run_command_generation(self):
        with mock.patch("shutil.which", return_value="/opt/bin/subliminal") as which, \
                mock.patch("subprocess.run") as run:
            code, data, err = run_cli_json(
                "scan", self.tmp, "--fetch", "--dry-run", "--langs", " en, es ,en "
            )
            self.assertEqual(code, 0, err)
            run.assert_not_called()
            which.assert_called_with("subliminal")

        entries = data["fetch"]
        self.assertEqual(len(entries), 2)
        by_video = {e["video"]: e for e in entries}
        self.assertEqual(set(by_video), {self.video_a, self.video_b})
        self.assertEqual([e["video"] for e in entries], sorted(by_video))

        for video, entry in by_video.items():
            expected_argv = [
                "/opt/bin/subliminal",
                "download",
                "--language",
                "en,es",
                "--",
                video,
            ]
            self.assertEqual(entry["argv"], expected_argv)
            self.assertEqual(entry["command"], shlex.join(expected_argv))
            self.assertTrue(entry["dry_run"])
            self.assertFalse(entry["executed"])
            self.assertIsNone(entry["returncode"])
            self.assertTrue(entry["ok"])
            self.assertNotIn("error", entry)
        self.assertEqual(data["errors"], [])

        # Human readable dry run prints (quoted) commands, never executes them.
        with mock.patch("shutil.which", return_value="/opt/bin/subliminal"), \
                mock.patch("subprocess.run") as run:
            code, out, err = run_cli(
                "scan", self.tmp, "--fetch", "--dry-run", "--langs", "en"
            )
            run.assert_not_called()
        self.assertEqual(code, 0, err)
        self.assertIn("Fetch (dry run): 2 video(s) missing subtitles", out)
        self.assertIn(
            "would run: /opt/bin/subliminal download --language en -- "
            + shlex.quote(self.video_b),
            out,
        )
        self.assertIn(shlex.quote(self.video_a), out)
        self.assertNotIn("Has.mkv", out)

    def test_dry_run_alone_only_plans(self):
        with mock.patch("shutil.which", return_value="/opt/bin/subliminal"), \
                mock.patch("subprocess.run") as run:
            code, data, err = run_cli_json("scan", self.tmp, "--dry-run")
        self.assertEqual(code, 0, err)
        run.assert_not_called()
        self.assertEqual(len(data["fetch"]), 2)
        self.assertTrue(all(e["dry_run"] and e["ok"] for e in data["fetch"]))
        self.assertTrue(all(e["argv"][0] == "/opt/bin/subliminal" for e in data["fetch"]))

    def test_without_fetch_flags_nothing_is_executed(self):
        with mock.patch("shutil.which", return_value="/opt/bin/subliminal"), \
                mock.patch("subprocess.run") as run:
            code, data, err = run_cli_json("scan", self.tmp)
        self.assertEqual(code, 0, err)
        run.assert_not_called()
        self.assertIsNone(data["fetch"])

    def test_fetch_executes_and_continues_after_failure(self):
        fake_results = [
            subprocess.CompletedProcess([], 1, stdout="", stderr="boom: no subtitles found"),
            subprocess.CompletedProcess([], 0, stdout="Downloaded subtitle\nSaved next to video", stderr=""),
        ]
        with mock.patch("shutil.which", return_value="/usr/bin/subliminal"), \
                mock.patch("subprocess.run", side_effect=fake_results) as run:
            code, data, err = run_cli_json("scan", self.tmp, "--fetch", "--langs", "en")
        self.assertEqual(code, 1)  # one download failed
        self.assertEqual(run.call_count, 2)

        # Each call receives an argv list (no shell) with "--" before the path.
        for call, video in zip(run.call_args_list, [self.video_a, self.video_b]):
            argv = call.args[0]
            self.assertEqual(
                argv, ["/usr/bin/subliminal", "download", "--language", "en", "--", video]
            )
            self.assertTrue(call.kwargs["capture_output"])
            self.assertTrue(call.kwargs["text"])
            self.assertFalse(call.kwargs["check"])
            self.assertNotIn("shell", call.kwargs)

        entries = {e["video"]: e for e in data["fetch"]}
        self.assertEqual(set(entries), {self.video_a, self.video_b})
        failed, ok = entries[self.video_a], entries[self.video_b]
        self.assertEqual((failed["returncode"], failed["ok"]), (1, False))
        self.assertTrue(failed["executed"])
        self.assertFalse(failed["dry_run"])
        self.assertEqual((ok["returncode"], ok["ok"]), (0, True))
        self.assertTrue(ok["executed"])
        # Download failures are tracked in the fetch entries, not scan errors.
        self.assertEqual(data["errors"], [])

        # Human readable output prints commands and results, and keeps going.
        fake_results = [
            subprocess.CompletedProcess([], 1, stdout="", stderr="boom: no subtitles found"),
            subprocess.CompletedProcess([], 0, stdout="Downloaded subtitle", stderr=""),
        ]
        with mock.patch("shutil.which", return_value="/usr/bin/subliminal"), \
                mock.patch("subprocess.run", side_effect=fake_results) as run:
            code, out, err = run_cli("scan", self.tmp, "--fetch", "--langs", "en")
        self.assertEqual(code, 1)
        self.assertEqual(run.call_count, 2)
        self.assertIn("running: /usr/bin/subliminal download --language en -- " + shlex.quote(self.video_a), out)
        self.assertIn("FAILED (exit 1)", out)
        self.assertIn("stderr: boom: no subtitles found", out)
        self.assertIn("ok (exit 0)", out)
        self.assertIn("stdout: Downloaded subtitle", out)

    def test_fetch_with_no_missing_videos_runs_nothing(self):
        empty = self.mkdir("complete")
        self.make("complete/Done.mkv")
        self.make("complete/Done.srt")
        with mock.patch("shutil.which", return_value="/usr/bin/subliminal"), \
                mock.patch("subprocess.run") as run:
            code, data, err = run_cli_json("scan", empty, "--fetch")
        self.assertEqual(code, 0, err)
        run.assert_not_called()
        self.assertEqual(data["fetch"], [])

    def test_fetch_start_error_is_reported_and_continues(self):
        with mock.patch("shutil.which", return_value="/usr/bin/subliminal"), \
                mock.patch("subprocess.run", side_effect=[OSError("exec format error"), subprocess.CompletedProcess([], 0, stdout="", stderr="")]) as run:
            code, data, err = run_cli_json("scan", self.tmp, "--fetch")
        self.assertEqual(code, 1)
        self.assertEqual(run.call_count, 2)
        entries = {e["video"]: e for e in data["fetch"]}
        self.assertFalse(entries[self.video_a]["ok"])
        self.assertIn("failed to start", entries[self.video_a]["error"])
        self.assertFalse(entries[self.video_a]["executed"])
        self.assertTrue(entries[self.video_b]["ok"])
        self.assertTrue(any("failed to start subliminal" in e for e in data["errors"]))

    @unittest.skipIf(os.name != "posix", "HOME based fallback test needs POSIX paths")
    def test_subliminal_lookup_falls_back_to_local_bin(self):
        home = self.mkdir("home")
        fallback = Path(home) / ".local" / "bin" / "subliminal"
        fallback.parent.mkdir(parents=True)
        fallback.write_text("#!/bin/sh\nexit 0\n")
        fallback.chmod(fallback.stat().st_mode | stat.S_IXUSR)

        with mock.patch.dict(os.environ, {"HOME": home}), \
                mock.patch("shutil.which", return_value=None):
            self.assertEqual(ml._find_subliminal(), str(fallback))

            # Non-executable fallback file is ignored.
            fallback.chmod(0o644)
            self.assertIsNone(ml._find_subliminal())

            # Executable, but PATH already wins when shutil.which finds one.
            fallback.chmod(0o755)
            with mock.patch("shutil.which", return_value="/usr/bin/subliminal"):
                self.assertEqual(ml._find_subliminal(), "/usr/bin/subliminal")

    def test_fetch_when_subliminal_missing_reports_error(self):
        empty_home = self.mkdir("empty_home")
        with mock.patch.dict(os.environ, {"HOME": empty_home}), \
                mock.patch("shutil.which", return_value=None), \
                mock.patch("subprocess.run") as run:
            code, data, err = run_cli_json("scan", self.tmp, "--fetch")
        self.assertEqual(code, 1)
        run.assert_not_called()
        self.assertEqual(len(data["fetch"]), 2)
        for entry in data["fetch"]:
            self.assertFalse(entry["ok"])
            self.assertFalse(entry["executed"])
            self.assertIn("subliminal executable not found", entry["error"])
        self.assertEqual(len(data["errors"]), 1)
        self.assertIn("subliminal executable not found", data["errors"][0])
        self.assertEqual(entry["argv"][0], "subliminal")

    def test_dry_run_when_subliminal_missing_still_prints_plan(self):
        empty_home = self.mkdir("empty_home")
        with mock.patch.dict(os.environ, {"HOME": empty_home}), \
                mock.patch("shutil.which", return_value=None), \
                mock.patch("subprocess.run") as run:
            code, data, err = run_cli_json("scan", self.tmp, "--dry-run")
        self.assertEqual(code, 0, err)
        run.assert_not_called()
        self.assertEqual(data["errors"], [])
        self.assertEqual(len(data["fetch"]), 2)
        for entry in data["fetch"]:
            self.assertEqual(entry["argv"][0], "subliminal")
            self.assertTrue(entry["ok"])
            self.assertFalse(entry["executed"])


# ---------------------------------------------------------------------------
# Robustness: permissions, symlinks, languages, CLI
# ---------------------------------------------------------------------------


class RobustnessTests(TempDirTestCase):
    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignores directory permissions")
    def test_unreadable_directory_is_reported_and_scan_continues(self):
        ok_video = self.make("ok.mkv")
        self.make("locked/inner.mkv")
        self.make("locked/secret.srt")
        locked = str(Path(self.tmp) / "locked")
        os.chmod(locked, 0o000)
        try:
            code, data, err = run_cli_json("scan", self.tmp)
        finally:
            os.chmod(locked, 0o755)
        self.assertEqual(code, 1)
        self.assertEqual([v["path"] for v in data["videos"]], [ok_video])
        self.assertTrue(any("cannot read directory" in e for e in data["errors"]), data["errors"])
        self.assertEqual(data["mismatched_subtitles"], [])
        self.assertIn("Errors (1):", err)

    def test_directory_symlinks_are_not_followed(self):
        outside_video = self.make("outside/secret.mkv")
        inside_video = self.make("root/inside.mkv")
        root = str(Path(self.tmp) / "root")
        linked_video = str(Path(root) / "linked_video.mkv")  # symlink, created below
        try:
            os.symlink(str(Path(self.tmp) / "outside"), str(Path(root) / "linked_dir"))
            os.symlink(str(Path(self.tmp) / "root"), str(Path(root) / "loop"))
            os.symlink(outside_video, linked_video)
        except (OSError, NotImplementedError) as exc:  # pragma: no cover
            self.skipTest(f"symlinks not supported: {exc}")

        code, data, err = run_cli_json("scan", root)
        self.assertEqual(code, 0, err)
        found = sorted(v["path"] for v in data["videos"])
        # The symlinked directory and symlink loop are not traversed; the
        # file symlink sitting directly in the scanned dir is treated as a file.
        self.assertEqual(found, sorted([inside_video, linked_video]))
        self.assertFalse(any("linked_dir" in p for p in found), found)
        self.assertNotIn(outside_video, found)
        self.assertEqual(data["summary"]["video_count"], 2)

    def test_broken_media_symlink_is_reported_not_fatal(self):
        ok_video = self.make("ok.mkv")
        root = str(Path(self.tmp))
        try:
            os.symlink(str(Path(self.tmp) / "nowhere.mkv"), str(Path(root) / "broken.mkv"))
        except (OSError, NotImplementedError) as exc:  # pragma: no cover
            self.skipTest(f"symlinks not supported: {exc}")
        code, data, err = run_cli_json("scan", root)
        self.assertEqual(code, 1)
        self.assertEqual([v["path"] for v in data["videos"]], [ok_video])
        self.assertTrue(any("cannot stat" in e and "broken.mkv" in e for e in data["errors"]))

    def test_invalid_langs_are_rejected(self):
        self.make("movie.mkv")
        for bad in [" , ", "en;rm -rf /", "en,;", ""]:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                with self.assertRaises(SystemExit) as ctx:
                    ml.main(["scan", self.tmp, "--langs", bad])
            self.assertEqual(ctx.exception.code, 2, bad)
            self.assertIn("language", err.getvalue(), (bad, err.getvalue()))

        # A language value that looks like another option is rejected by
        # argparse as a usage error too.
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
            ml.main(["scan", self.tmp, "--langs", "--all"])
        self.assertEqual(ctx.exception.code, 2)

    def test_parse_langs_keeps_order_and_deduplicates(self):
        self.assertEqual(ml.parse_langs("en, es,en , pt-BR"), ["en", "es", "pt-BR"])
        self.assertEqual(ml.parse_langs("en"), ["en"])

    def test_script_is_executable_and_has_shebang(self):
        data = SCRIPT.read_bytes()
        self.assertTrue(data.startswith(b"#!"), "script must start with a shebang")
        self.assertTrue(os.access(SCRIPT, os.X_OK), "script must be executable")

    def test_help_and_version_via_subprocess(self):
        # These invocations exercise the shebang and the real CLI entry point;
        # they never scan or download anything.
        version = subprocess.run(
            [str(SCRIPT), "--version"], capture_output=True, text=True, check=False
        )
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertIn(f"media-librarian {ml.__version__}", version.stdout)

        help_top = subprocess.run(
            [str(SCRIPT), "--help"], capture_output=True, text=True, check=False
        )
        self.assertEqual(help_top.returncode, 0, help_top.stderr)
        self.assertIn("scan", help_top.stdout)

        help_scan = subprocess.run(
            [str(SCRIPT), "scan", "--help"], capture_output=True, text=True, check=False
        )
        self.assertEqual(help_scan.returncode, 0, help_scan.stderr)
        for option in ["--json", "--langs", "--index", "--fetch", "--dry-run", "PATH"]:
            self.assertIn(option, help_scan.stdout)

        missing_args = subprocess.run(
            [str(SCRIPT), "scan"], capture_output=True, text=True, check=False
        )
        self.assertEqual(missing_args.returncode, 2)

    def test_end_to_end_subprocess_scan_json(self):
        video = self.make("My Movie (2020) café.mkv", b"video-bytes")
        self.make("My Movie (2020) café.en.srt", b"1\n00:00:01,000 --> 00:00:02,000\nHi\n")
        missing = self.make("Nested Dir/No Subs Yet.mp4", b"12345")
        result = subprocess.run(
            [str(SCRIPT), "scan", self.tmp, "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["summary"]["video_count"], 2)
        self.assertEqual(data["summary"]["with_subtitles"], 1)
        self.assertEqual(data["summary"]["without_subtitles"], 1)
        self.assertEqual(data["missing_subtitles"], [missing])
        by_path = {v["path"]: v for v in data["videos"]}
        self.assertTrue(by_path[video]["has_subtitle"])
        self.assertEqual(by_path[video]["subtitle_count"], 1)
        self.assertEqual(by_path[video]["size"], len(b"video-bytes"))


if __name__ == "__main__":
    unittest.main()
