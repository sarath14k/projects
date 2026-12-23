# media-librarian

A small, dependency-free Python 3 command line tool for mpv users who keep a
local video library: it scans folders for video files, checks whether each
video has a matching subtitle file next to it, reports videos with missing
subtitles (plus suspicious file names), can keep a SQLite index of scanned
videos, and can ask the [`subliminal`](https://github.com/Diaoul/subliminal)
CLI to download subtitles for the videos that need them.

- Python 3 standard library only (no third-party packages).
- Never touches, renames or deletes your media files.
- Network access only happens when you explicitly pass `--fetch` without
  `--dry-run`.

## Requirements

- Python 3.8 or newer (developed and tested with Python 3.14 on Linux).
- Optional: the `subliminal` CLI on `PATH` or at `~/.local/bin/subliminal`,
  only needed for `--fetch` without `--dry-run`.

## Files

```
media-librarian            executable script (shebang, stdlib only)
tests/
  __init__.py
  test_media_librarian.py  unittest suite (no network)
README.md
```

## Usage

```
media-librarian scan PATH [PATH ...] [--json] [--langs en] [--index DB]
                          [--fetch] [--dry-run]
media-librarian --help
media-librarian scan --help
media-librarian --version
```

`PATH` can be a directory (searched recursively) or a single video/subtitle
file. Run the script straight from this folder (`./media-librarian ...`) or
copy/symlink it somewhere on your `PATH`, e.g.
`ln -s "$PWD/media-librarian" ~/.local/bin/media-librarian`.

### Options

| Option | Meaning |
| --- | --- |
| `--json` | Print the whole report as one JSON document on stdout. Human progress and errors go to stderr, so stdout stays machine readable. |
| `--langs LANGS` | Comma separated language codes passed to subliminal, e.g. `en` (default) or `en,es`. Duplicates and spaces are ignored; codes are validated. |
| `--index DB` | Create/update the SQLite index at `DB` (see below). |
| `--fetch` | For every video missing subtitles, run `subliminal download --language <langs> -- <video>`. |
| `--dry-run` | Never execute anything; print the subliminal commands that would run. Combine with `--fetch` (`--fetch --dry-run`) for a preview. Using `--dry-run` alone is also safe and only plans. |

Nothing is ever executed unless `--fetch` is given **and** `--dry-run` is not.

### Exit codes

- `0`: scan completed, no scan/index/fetch errors (a dry run is always `0`
  unless scanning itself had errors).
- `1`: at least one path was missing/unreadable, a file could not be stat'ed,
  the index could not be written, `subliminal` was not found for a real
  `--fetch`, or a download command failed. Everything else is still reported.
- `2`: command line usage error (argparse).

## What gets scanned

- Video extensions (case-insensitive): `.mkv .mp4 .avi .mov .webm .m4v .ts .flv`
- Subtitle extensions (case-insensitive): `.srt .ass .ssa .vtt .sub`

Directories are walked recursively. Symlinked **directories** are never
followed (including symlink loops), though a symlink to a directory passed
explicitly as `PATH` is scanned. Symlinks to files are treated as regular
files. Permission errors are collected into the report/errors list and the scan
continues with whatever is readable; empty directories are simply fine. Paths
are stored as absolute paths (with `~` expanded) without resolving symlinks.

### Matching rules

A subtitle belongs to a video when:

1. both files are in the same directory, and
2. the subtitle filename stem starts with the video filename stem.

So for `Movie.mkv` all of these match: `Movie.srt`, `Movie.en.srt`,
`Movie.forced.ass`, `Movie.en.forced.ssa`. A video has a subtitle when at
least one subtitle matches it.

The prefix rule is deliberately simple. It means `Movie2.srt` also counts as a
subtitle for `Movie.mkv`, and that `Movie.en.srt` would match both `Movie.mkv`
and a hypothetical `Movie.en.mkv`. Matching is case-sensitive on the stem,
like Linux file systems.

### Report sections

- **Summary**: video count, videos with/without subtitles, subtitle file
  count, matched/unmatched subtitle counts.
- **Videos missing subtitles**: videos with no matching subtitle file.
- **Potential naming mismatches**: subtitle files in scanned directories that
  match no video in that directory (e.g. a typo like `Move.en.srt`). For a
  single-file scan only the explicitly passed subtitle can show up here;
  sibling subtitles are peeked at for matching but not reported as mismatches.
- **Possible duplicate videos**: videos in the same directory whose normalised
  stem (lowercase, letters/digits only) is identical, e.g. `Movie.mkv` and
  `Movie.mp4`, or `Movie.mkv` and `movie.mkv`.
- **Oddly named files**: heuristics for copy/duplicate markers and odd casing:
  `Movie - Copy.mkv`, `Movie (1).mkv`, `Movie [2].mkv`, leading/trailing
  whitespace, hidden dot-files, or uppercase extensions such as `Film.MKV`.
  Release years like `Movie (2020).mkv` are not flagged. These are hints only,
  not errors.

Example human output:

```
Scanned 1 path(s):
  /home/me/Videos

Videos: 4 (with subtitles: 3, without subtitles: 1)
Subtitle files: 4 (matched: 3, unmatched: 1)

Videos missing subtitles (1):
  - /home/me/Videos/Show/Season 1/Episode 1.mkv

Potential naming mismatches - subtitle files matching no video (1):
  - /home/me/Videos/Show/Season 1/Episode3.srt

Oddly named files (1):
  - /home/me/Videos/Movie (1).mkv

SQLite index: /home/me/.cache/media-librarian.db (upserted 4 video(s), removed 0 stale)
```

## JSON output

With `--json` stdout contains a single JSON object:

```json
{
  "version": "1.0.0",
  "roots": ["/home/me/Videos"],
  "summary": {
    "video_count": 2,
    "with_subtitles": 1,
    "without_subtitles": 1,
    "subtitle_count": 2,
    "matched_subtitle_count": 1,
    "unmatched_subtitle_count": 1,
    "duplicate_group_count": 0,
    "odd_name_count": 0
  },
  "videos": [
    {
      "path": "/home/me/Videos/Movie.mkv",
      "directory": "/home/me/Videos",
      "size": 123456,
      "mtime": 1700000000.0,
      "has_subtitle": true,
      "subtitle_count": 1,
      "subtitles": ["/home/me/Videos/Movie.en.srt"]
    }
  ],
  "missing_subtitles": ["/home/me/Videos/Other.mp4"],
  "mismatched_subtitles": ["/home/me/Videos/Stray.srt"],
  "duplicate_candidates": [],
  "odd_names": [],
  "index": null,
  "fetch": null,
  "errors": []
}
```

- `index` is `null` without `--index`, otherwise
  `{"path": "...", "upserted": N, "removed_stale": N}`.
- `fetch` is `null` unless `--fetch`/`--dry-run` was used, otherwise a list of
  `{"video", "argv", "command", "dry_run", "executed", "returncode", "ok"}`
  entries (plus `"error"` when relevant).
- `errors` lists non-fatal problems such as missing paths or unreadable
  directories. Failures of individual downloads are recorded in `fetch[].ok`.

## SQLite index (`--index DB`)

The database is created if needed (missing parent directories are created) with
this table:

```sql
CREATE TABLE IF NOT EXISTS media (
    path TEXT PRIMARY KEY,
    video_size INTEGER,
    video_mtime REAL,
    has_subtitle INTEGER,     -- 0 or 1
    subtitle_count INTEGER,   -- number of matching subtitle files
    updated_at REAL           -- time.time() of this scan
);
```

- Every scanned video is upserted (`INSERT ... ON CONFLICT(path) DO UPDATE`).
- Stale cleanup is intentionally conservative: after upserting, rows that fall
  under one of the scanned roots (or equal a scanned file path) whose file no
  longer exists on disk are deleted. Rows for files that still exist but were
  not part of this scan are kept, so scanning a subfolder does not wipe the
  rest of the index.
- The index reflects the state found by the scan; it is not re-scanned after
  `--fetch` downloads new subtitles. Run `scan --index` again for that.

## Fetching subtitles (`--fetch` / `--dry-run`)

For each video in `missing_subtitles` the tool builds this argument list:

```
<subliminal> download --language <langs joined by ","> -- <video path>
```

- `<subliminal>` is `shutil.which("subliminal")`, falling back to
  `~/.local/bin/subliminal` if that file exists and is executable.
- Commands are run with `subprocess.run(argv, check=False, capture_output=True,
  text=True)`; no shell is involved, so spaces, quotes and unicode in names are
  safe.
- `--fetch` runs the commands in order. Each command and its result are
  printed. A non-zero exit (or failure to start) is reported, added to the
  fetch results, and the loop continues with the next video; the final exit
  code is then `1`.
- `--fetch --dry-run` (or just `--dry-run`) prints `would run: ...` lines with
  shell-quoted arguments and executes nothing. If subliminal cannot be found in
  a dry run, the placeholder `subliminal` is shown and the dry run still exits
  `0`.
- If subliminal cannot be found for a real `--fetch`, each missing video gets
  an entry with `ok: false` and the error is reported; the exit code is `1`.
- In `--json` mode, fetch progress goes to stderr and the results are included
  in the JSON `fetch` list.

## Tests

The suite uses `unittest` only and never touches the network or your media.
`subprocess.run` and `shutil.which` are mocked for fetch tests.

```sh
cd /home/sarath/projects/media-librarian
python3 -m unittest discover -s tests -v
```

Covered: recursive video discovery (all extensions, uppercase extensions,
ignored files, empty dirs), subtitle matching variants, missing subtitle
detection, mismatched subtitle reports, duplicate/odd-name heuristics, JSON
output with unicode/space names, SQLite schema/upsert/update/stale cleanup,
fetch dry-run command generation, mocked fetch success/failure/start errors,
subliminal lookup fallback, permission errors, symlinked directories/loops,
broken symlinks, invalid `--langs`, `--help`/`--version`, and an end-to-end
subprocess scan.

## Caveats

- Subtitle matching is a pure filename-prefix check in the same directory; it
  does not inspect subtitle contents/languages and does not look in `Subs/`
  subfolders or other directories.
- Duplicate and odd-name detection are heuristics meant as hints; identical
  copies with different stems are not detected as duplicates.
- `subliminal` itself decides which subtitle providers to use and how it names
  downloaded files; media-librarian does not verify the downloaded result or
  refresh the index afterwards.
- The index stores absolute paths, so moving a library means old rows for
  files under the old root stay until that old root is scanned (or the
  database is removed). Stale rows are only removed when their file no longer
  exists.
- Unicode filenames are printed as-is (stdout/stderr are configured with
  `errors="replace"` so exotic terminals cannot crash the scan).
