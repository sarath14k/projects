# dotfiles-drift

A small, dependency-free Python 3 tool that compares the live home directory
against a dotfiles repository laid out like `/home/sarath/dotfiles`, reports
drift in human-readable or JSON form, and can sync live changes **back into the
repository** (never the other way around).

```
<repo>/
  manifest.txt              # paths relative to $HOME, one per line
  home/
    <relative-path>         # captured copies of the manifest paths
```

`manifest.txt` rules match the existing `capture.sh` / `install.sh` scripts:

- Blank lines are ignored.
- Lines whose first non-whitespace character is `#` are ignored.
- Surrounding whitespace is stripped; internal spaces in paths are preserved
  (e.g. `projects/cachy scripts`).
- Duplicate entries (after normalization) are compared once.
- Every path must stay inside both `$HOME` and `<repo>/home`; absolute paths,
  `..` components, and paths whose parent directory resolves through a symlink
  outside either root are rejected with exit code `2`.

Only the Python 3 standard library is used. The program is a single executable
script: `dotfiles-drift`.

## Usage

```sh
./dotfiles-drift [options]
```

| Option | Description |
| --- | --- |
| `--repo DIR` | Dotfiles repository root. Default: `~/dotfiles`. |
| `--home DIR` | Live home directory to compare. Default: `$HOME`. |
| `--manifest PATH` | Manifest file. Default: `<repo>/manifest.txt`. The file is required; a missing manifest is an error (exit `2`). |
| `--json` | Print a structured JSON report instead of human-readable output. |
| `--quiet` | Human mode only: print just the summary lines (no per-entry detail, no diffs). Has no effect on `--json`. |
| `--diff` | Include unified diffs for changed text files (regular files whose two sides are each <= 1 MiB and valid UTF-8 with no NUL in the first 8 KiB). Diffs are oriented repo -> live. |
| `--sync` | Copy only-live and modified items from live home into `<repo>/home`. Never modifies live files and never deletes repo-only files. |
| `--dry-run` | Show the sync actions without changing anything. `--dry-run` alone acts as a sync preview, so nothing is written. |
| `--help` | Show help and exit `0`. |
| `--version` | Show version and exit `0`. |

Examples:

```sh
# Read-only report
./dotfiles-drift --repo ~/dotfiles --home ~

# Summary only, or machine-readable JSON
./dotfiles-drift --quiet
./dotfiles-drift --json

# Show what --sync would do, then apply it
./dotfiles-drift --sync --dry-run
./dotfiles-drift --sync
```

## Comparison model

For every manifest path, the live path `$HOME/<rel>` is compared with the repo
path `<repo>/home/<rel>`:

- **identical** – every leaf matches (content SHA-256, type, symlink target).
- **modified** – at least one leaf differs: regular file content, symlink
  target, or file type (file/dir/symlink/special mismatch).
- **only-live** – exists in live home but not in the repo (drift to capture).
- **only-repo** – exists in the repo but not in live home (restore candidate).
- **missing** – listed in the manifest but absent from both sides (reported
  separately by status `missing`; not counted as drift).
- **special** – both sides exist as special files (FIFO/socket/device);
  reported but not compared or synced.
- **error** – unreadable/unscannable item (forces exit code `2`).

Directory pairs are compared recursively:

- Child names are merged and processed in sorted order for deterministic output.
- Directories named `.git` are skipped at every depth. Nothing else is ignored.
- Symlinks are compared with `os.readlink` and are **never followed**, so a
  symlink to a directory is a leaf (`symlink`), not a traversed directory.
- Regular files are compared by size first, then SHA-256 (chunked reads) only
  when sizes match; modified files still get hashes recorded where readable.
- Extra subtrees on either side are enumerated leaf-by-leaf. Non-empty
  directories are represented by their leaves; empty directories get their own
  `dir` change record.
- Type mismatches (for example a live file where the repo has a directory) are
  reported once at the mismatching path; the directory side is not descended
  into.
- Item-level change statuses use the same terms: `modified` (reasons `content`,
  `symlink-target`, `type-mismatch`), `only-live` (`added-live`,
  `added-empty-dir`, or `special-file`), `only-repo` (`missing-live`,
  `missing-empty-dir`, or `special-file`), `special`, and `error`.

No file content is read for special files, and symlink targets are not
resolved/opened.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | No drift: modified, only-live, and only-repo counts are all zero. |
| `1` | Drift detected (modified, only-live, or only-repo items exist). |
| `2` | Usage, configuration, manifest validation, scan/hash, or sync error. |

Notes:

- `missing` entries (absent in both home and repo) are reported but do not make
  the exit code `1`; `special` entries present identically on both sides also do
  not count as drift. Special files present on only one side do count as
  only-live/only-repo drift and are not synced.
- The exit code reflects the comparison performed at scan time. `--sync`
  applies repository updates after comparing, so a successful `--sync` that
  fixed all drift still exits `1` if drift existed when the scan ran. A
  subsequent scan exits `0`.
- If any runtime/scan/sync error occurred, exit code `2` takes precedence over
  drift (`1`).

## Sync behavior (`--sync`, `--dry-run`)

Sync only writes inside `<repo>/home`. Live files are never modified, moved, or
deleted.

| Comparison finding | Sync action |
| --- | --- |
| `only-live` regular file | `mkdir` parent dirs as needed, then `shutil.copy2` live -> repo (mode/mtime preserved). |
| `only-live` symlink | Create parent dirs, replace an existing repo file/symlink leaf if needed, `os.symlink(readlink(live), repo)`. |
| `only-live` empty directory | `mkdir` in repo. |
| `modified` content | `shutil.copy2` live -> repo (overwrites the repo file). |
| `modified` symlink target | Replace repo symlink with live target. |
| `type-mismatch`, live directory vs repo file/symlink | Unlink repo leaf, create directory, recursively copy live regular files (`copy2`) and symlinks (skipping `.git` and special files). |
| `type-mismatch`, live file/symlink vs repo file/symlink | Replace repo leaf with live file (`copy2`) or symlink. |
| `type-mismatch`, live file/symlink vs repo **directory** | **Skipped** and reported: replacing it would delete repo-only files. Resolve manually. |
| `only-repo` anything | **Untouched**; listed as repo-only drift and counted in `sync.untouched_repo_only`. |
| Special files / unreadable items | Skipped and reported; never copied. |

Safety rules enforced during planning and execution:

- Manifest paths are validated before scanning (no absolute paths, no `..`, no
  NUL bytes, parent realpaths must stay under `$HOME` and `<repo>`).
- Every repository write re-checks lexical containment under the repo root and
  refuses to write through a symlinked parent directory.
- Copying to an existing repo symlink unlinks the symlink first, so `copy2`
  cannot write through it to a file outside the repo.
- Repo directories are never recursively deleted by sync.
- Each action is independent; one failure is recorded in `sync.errors` without
  aborting the remaining actions, and errors force exit code `2`.

`--dry-run` reports the same action list with `status: "dry-run"` and performs
no filesystem writes, creates no directories, and does not touch live files.

## Human-readable output

Output is grouped by entry status (modified, only in home, only in repo,
missing, errors, special, identical). Each entry line shows its live/repo types,
regular-file byte totals per side, and non-zero item counts. Item lines use
short marks:

- `~` content or symlink-target modification
- `!` type mismatch / entry drift
- `+` only in home (missing from repo)
- `-` only in repo (missing from home)
- `?` missing in both
- `*` special file
- `x` error

`--diff` prints unified diffs (with `--- repo/home/<path>` and `+++ live/<path>`
headers) directly after the corresponding content change. Binary and >1 MiB
files show `(diff skipped: binary)` / `(diff skipped: large)` instead.

`--quiet` prints only:

```
Summary: ...
Changes: ...
Sizes:   ...
Drift detected. | No drift detected.
Sync: ...            # only with --sync / --dry-run
```

## JSON output shape

`--json` prints one JSON object to stdout (errors and usage failures go to
stderr with exit `2`; sync/scan errors are also embedded in the report):

```json
{
  "tool": "dotfiles-drift",
  "version": "1.0.0",
  "home": "/home/user",
  "repo": "/home/user/dotfiles",
  "manifest": "/home/user/dotfiles/manifest.txt",
  "dry_run": false,
  "entries": [
    {
      "path": ".bashrc",
      "status": "modified",
      "live_type": "file",
      "repo_type": "file",
      "counts": {
        "identical": 0,
        "modified": 1,
        "only_live": 0,
        "only_repo": 0,
        "special": 0
      },
      "sizes": {"live": 123, "repo": 120},
      "changes": [
        {
          "path": ".bashrc",
          "status": "modified",
          "reason": "content",
          "kind": "file",
          "live_type": "file",
          "repo_type": "file",
          "live_size": 123,
          "repo_size": 120,
          "live_sha256": "...",
          "repo_sha256": "...",
          "diff": "--- repo/home/.bashrc\n+++ live/.bashrc\n..."
        }
      ]
    }
  ],
  "summary": {
    "entries": 1,
    "entry_status": {
      "identical": 0,
      "modified": 1,
      "only_live": 0,
      "only_repo": 0,
      "missing": 0,
      "error": 0,
      "special": 0
    },
    "changes": {
      "identical": 0,
      "modified": 1,
      "only_live": 0,
      "only_repo": 0,
      "special": 0
    },
    "sizes": {"home": 123, "repo": 120},
    "drift": true,
    "drifted_entries": 1
  },
  "errors": [],
  "sync": {
    "enabled": false,
    "dry_run": false,
    "actions": [],
    "skipped": [],
    "errors": [],
    "untouched_repo_only": []
  }
}
```

- `path` values in `entries` and `changes` are relative to `$HOME` (with `/`
  separators). `sizes` and `counts` on an entry cover the whole manifest path
  tree.
- `summary.changes.special` counts special-file change records (including
  special files that are only-live/only-repo, which also count under the
  corresponding drift key).
- When `--sync`/`--dry-run` is used, each action has `op` (`copy`, `mkdir`,
  `symlink`, `replace-file`, `replace-symlink`, `replace-dir`), `path`, `source`
  (`null` for `mkdir`), `destination` (absolute paths), `reason`, `status`
  (`dry-run`, `done`, or `error`), and `target` for symlink actions. `skipped`
  holds `{path, reason}` items; `errors` holds sync error strings.
- `diff` is present on content changes only when `--diff` is given and the
  files are small UTF-8 text; otherwise `diff_skipped` is `"binary"`,
  `"large"`, or `"unreadable"`.

## Tests

Tests use temporary fixtures only and never touch `~/dotfiles` or live dotfiles.
Run them from the project directory:

```sh
python3 -m unittest discover -s tests -v
```

The suite covers identical/modified/only-live/only-repo/missing entries,
directory recursion, empty directories, type mismatches, symlink targets and
non-following directory symlinks, `.git` skipping, manifest comments/blanks and
paths with spaces, `--manifest`, JSON shape, `--quiet`, `--diff` with text,
binary, and >1 MiB files, `--sync` + `--dry-run` (actions, copy2 metadata,
repo-only preservation, live immutability, type-mismatch replacement/skipping,
symlink-destination safety), special files, path-traversal rejection (including
symlinked parent escapes), missing manifest/dirs, CLI errors, defaults via
`$HOME`, and executable/shebang checks.

## Caveats and limitations

- Only manifest paths are examined. Extra files under `<repo>/home` that are not
  reachable through a manifest entry (for example `home/scripts/...` when
  `scripts` is not in `manifest.txt`) are intentionally ignored.
- Directory permission bits, ownership, xattrs, ACLs, mtimes of directories,
  and directory modes are not compared; regular file content/type/symlink
  target are. Sync preserves file metadata via `shutil.copy2` but creates
  directories with default modes.
- Inline `#` comments in manifest lines are not stripped (only full-line
  comments are ignored), unlike `capture.sh`'s `line%%#*` behaviour; this keeps
  `#` characters legal in filenames. Surrounding whitespace is stripped.
- Git submodule directories named `.git` inside a comparison tree are skipped in
  their entirety, as required for `.git` anywhere.
- Special files (FIFOs, sockets, device nodes) are reported and counted on the
  side where they exist, but are never read, diffed, or synced. A special file
  present identically on both sides produces a `special` entry but is not
  counted as drift.
- `--diff` treats non-UTF-8 content as binary and skips diffs for files over
  1 MiB (measured on either side).
- Exit code `1` after `--sync` means drift existed at scan time (and possibly
  persisted, e.g. repo-only paths); run the tool again to confirm a clean tree.
