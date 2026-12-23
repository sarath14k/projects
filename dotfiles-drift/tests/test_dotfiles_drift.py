#!/usr/bin/env python3
"""Unit/integration tests for the dotfiles-drift CLI.

Every test builds an isolated temporary home/repo/manifest fixture, so the
real ~/dotfiles repository and real home dotfiles are never modified.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Absolute path to the executable under test.
SCRIPT = Path(__file__).resolve().parent.parent / "dotfiles-drift"


def write(path: Path, data="", mode=None):
    """Create a parent directory and write text/bytes to *path*."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")
    if mode is not None:
        os.chmod(path, mode)
    return path


def make_symlink(path: Path, target: str):
    """Create (or replace) a symlink at *path* pointing at *target*."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(path):
        if path.is_dir() and not path.is_symlink():
            raise RuntimeError(f"refusing to replace directory with symlink: {path}")
        os.unlink(path)
    os.symlink(target, path)
    return path


def snapshot(root: Path):
    """Capture type/mode/mtime/content/target of every node under *root*.

    Used to prove read-only operations leave the tree byte-for-byte untouched.
    """
    result = {}
    if not os.path.lexists(root):
        return result
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        filenames.sort()
        cur_path = Path(current)
        names = list(dirnames) + list(filenames)
        for name in names:
            path = cur_path / name
            rel = str(path.relative_to(root))
            st = os.lstat(path)
            if stat.S_ISLNK(st.st_mode):
                result[rel] = ("symlink", os.readlink(path), st.st_mtime_ns)
            elif stat.S_ISDIR(st.st_mode):
                result[rel] = ("dir", stat.S_IMODE(st.st_mode), st.st_mtime_ns)
            elif stat.S_ISREG(st.st_mode):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                result[rel] = (
                    "file",
                    stat.S_IMODE(st.st_mode),
                    st.st_mtime_ns,
                    st.st_size,
                    digest,
                )
            else:
                result[rel] = ("special", stat.S_IFMT(st.st_mode), st.st_mtime_ns)
    return result


class Fixture:
    """Temporary home + dotfiles repo fixture with manifest helpers."""

    def __init__(self, tmpdir):
        self.root = Path(tmpdir)
        self.home = self.root / "live-home"
        self.repo = self.root / "repo"
        self.repo_home = self.repo / "home"
        self.home.mkdir()
        self.repo_home.mkdir(parents=True)

    def manifest(self, *lines):
        """Write manifest.txt from raw lines (comments/blanks allowed)."""
        content = "\n".join(lines) + ("\n" if lines else "")
        write(self.repo / "manifest.txt", content)

    def live(self, rel, data="", mode=None):
        return write(self.home / rel, data, mode)

    def repo_file(self, rel, data="", mode=None):
        return write(self.repo_home / rel, data, mode)

    def live_link(self, rel, target):
        return make_symlink(self.home / rel, target)

    def repo_link(self, rel, target):
        return make_symlink(self.repo_home / rel, target)

    def live_dir(self, rel):
        path = self.home / rel
        path.mkdir(parents=True, exist_ok=True)
        return path

    def repo_dir(self, rel):
        path = self.repo_home / rel
        path.mkdir(parents=True, exist_ok=True)
        return path

    def run(self, *args, env=None, direct=False):
        """Invoke the CLI against this fixture and return CompletedProcess."""
        cmd = [str(SCRIPT)] if direct else [sys.executable, str(SCRIPT)]
        cmd += ["--repo", str(self.repo), "--home", str(self.home), *args]
        return subprocess.run(cmd, capture_output=True, text=True, env=env)

    def run_json(self, *args):
        """Invoke with --json and parse stdout as JSON."""
        proc = self.run("--json", *args)
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:  # pragma: no cover - debug helper
            raise AssertionError(
                f"invalid JSON (exit {proc.returncode}): {proc.stdout!r} "
                f"stderr={proc.stderr!r}"
            ) from exc
        return proc, data


def entry_by_path(report, path):
    """Find a single entry record by manifest path."""
    matches = [e for e in report["entries"] if e["path"] == path]
    if len(matches) != 1:
        raise AssertionError(f"expected one entry for {path!r}, got {len(matches)}")
    return matches[0]


def change_paths(entry):
    """Map change path -> change record for compact assertions."""
    return {c["path"]: c for c in entry["changes"]}


class DotfilesDriftTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="dotfiles-drift-test-")
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(self._tmp.name)

    # -- basic comparison ---------------------------------------------------

    def test_identical_trees_and_git_skipped_exit_zero(self):
        self.fx.manifest(
            "# comment line",
            "",
            "   # indented comment",
            ".bashrc",
            ".config/kitty",
        )
        self.fx.live(".bashrc", "same bashrc\n")
        self.fx.repo_file(".bashrc", "same bashrc\n")
        # Identical directory tree, including a nested file.
        self.fx.live(".config/kitty/kitty.conf", "font_size 11\n")
        self.fx.repo_file(".config/kitty/kitty.conf", "font_size 11\n")
        self.fx.live(".config/kitty/sub/theme.conf", "theme dark\n")
        self.fx.repo_file(".config/kitty/sub/theme.conf", "theme dark\n")
        # .git contents differ on both sides and must be ignored entirely.
        self.fx.live(".config/kitty/.git/HEAD", "ref: refs/heads/live\n")
        self.fx.repo_file(".config/kitty/.git/HEAD", "ref: refs/heads/repo\n")
        self.fx.live(".config/kitty/.git/only-live", "x\n")
        self.fx.repo_file(".config/kitty/.git/only-repo", "y\n")

        proc, report = self.fx.run_json()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(report["summary"]["drift"])
        self.assertEqual(report["summary"]["drifted_entries"], 0)
        self.assertEqual(report["summary"]["entry_status"]["identical"], 2)
        self.assertEqual(report["summary"]["changes"]["identical"], 3)
        self.assertEqual(report["summary"]["changes"]["modified"], 0)
        self.assertEqual(report["summary"]["changes"]["only_live"], 0)
        self.assertEqual(report["summary"]["changes"]["only_repo"], 0)
        self.assertEqual(entry_by_path(report, ".bashrc")["status"], "identical")
        kitty = entry_by_path(report, ".config/kitty")
        self.assertEqual(kitty["status"], "identical")
        # Nothing from .git may appear anywhere in the report.
        self.assertNotIn(".git", json.dumps(report))

        human = self.fx.run()
        self.assertEqual(human.returncode, 0, human.stderr)
        self.assertIn("No drift detected.", human.stdout)
        self.assertIn("Identical", human.stdout)

    def test_modified_file_diff_and_json_hashes(self):
        self.fx.manifest(".bashrc")
        self.fx.live(".bashrc", "line one\nline two LIVE\nline three\n")
        self.fx.repo_file(".bashrc", "line one\nline two REPO\nline three\n")

        proc, report = self.fx.run_json()
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertTrue(report["summary"]["drift"])
        self.assertEqual(report["summary"]["entry_status"]["modified"], 1)
        entry = entry_by_path(report, ".bashrc")
        self.assertEqual(entry["status"], "modified")
        self.assertEqual(entry["live_type"], "file")
        self.assertEqual(entry["repo_type"], "file")
        self.assertEqual(entry["counts"]["modified"], 1)
        self.assertEqual(len(entry["changes"]), 1)
        change = entry["changes"][0]
        self.assertEqual(change["status"], "modified")
        self.assertEqual(change["reason"], "content")
        self.assertNotEqual(change["live_sha256"], change["repo_sha256"])
        self.assertEqual(len(change["live_sha256"]), 64)
        self.assertEqual(len(change["repo_sha256"]), 64)
        self.assertEqual(
            change["live_sha256"],
            hashlib.sha256(b"line one\nline two LIVE\nline three\n").hexdigest(),
        )
        self.assertGreater(entry["sizes"]["live"], 0)
        self.assertGreater(entry["sizes"]["repo"], 0)

        # --diff must emit a real unified diff oriented repo -> live.
        diff_proc = self.fx.run("--diff")
        self.assertEqual(diff_proc.returncode, 1)
        self.assertIn("--- repo/home/.bashrc", diff_proc.stdout)
        self.assertIn("+++ live/.bashrc", diff_proc.stdout)
        self.assertIn("-line two REPO", diff_proc.stdout)
        self.assertIn("+line two LIVE", diff_proc.stdout)
        # JSON --diff embeds the same diff string.
        diff_json_proc, diff_report = self.fx.run_json("--diff")
        self.assertEqual(diff_json_proc.returncode, 1)
        diff_change = entry_by_path(diff_report, ".bashrc")["changes"][0]
        self.assertIn("-line two REPO", diff_change["diff"])
        self.assertIn("+line two LIVE", diff_change["diff"])

    def test_binary_and_large_files_skip_diff(self):
        self.fx.manifest("binary.dat", "large.txt")
        # Same-size binary pair containing NUL bytes.
        self.fx.live("binary.dat", b"\x00\x01LIVE\xff")
        self.fx.repo_file("binary.dat", b"\x00\x01REPO\xff")
        # > 1 MiB same-size text files so only the size gate applies.
        size = 1024 * 1024 + 16
        self.fx.live("large.txt", ("A" * (size - 1) + "\n").encode())
        self.fx.repo_file("large.txt", ("B" * (size - 1) + "\n").encode())

        proc, report = self.fx.run_json("--diff")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        binary_change = entry_by_path(report, "binary.dat")["changes"][0]
        large_change = entry_by_path(report, "large.txt")["changes"][0]
        self.assertEqual(binary_change["reason"], "content")
        self.assertEqual(binary_change["diff_skipped"], "binary")
        self.assertNotIn("diff", binary_change)
        self.assertEqual(large_change["reason"], "content")
        self.assertEqual(large_change["diff_skipped"], "large")
        self.assertNotIn("diff", large_change)

        # Human --diff output notes the skip instead of dumping bytes.
        human = self.fx.run("--diff")
        self.assertEqual(human.returncode, 1)
        self.assertIn("(diff skipped: binary)", human.stdout)
        self.assertIn("(diff skipped: large)", human.stdout)

    def test_only_live_only_repo_and_missing_both(self):
        self.fx.manifest("live-only.txt", "repo-only.txt", "gone.txt")
        self.fx.live("live-only.txt", "capture me\n")
        self.fx.repo_file("repo-only.txt", "restore me\n")

        proc, report = self.fx.run_json()
        self.assertEqual(proc.returncode, 1, proc.stderr)
        live_entry = entry_by_path(report, "live-only.txt")
        repo_entry = entry_by_path(report, "repo-only.txt")
        gone_entry = entry_by_path(report, "gone.txt")

        self.assertEqual(live_entry["status"], "only-live")
        self.assertEqual(live_entry["live_type"], "file")
        self.assertIsNone(live_entry["repo_type"])
        self.assertEqual(live_entry["counts"]["only_live"], 1)
        self.assertEqual(live_entry["changes"][0]["reason"], "added-live")

        self.assertEqual(repo_entry["status"], "only-repo")
        self.assertIsNone(repo_entry["live_type"])
        self.assertEqual(repo_entry["repo_type"], "file")
        self.assertEqual(repo_entry["counts"]["only_repo"], 1)
        self.assertEqual(repo_entry["changes"][0]["reason"], "missing-live")

        self.assertEqual(gone_entry["status"], "missing")
        self.assertEqual(gone_entry["changes"], [])

        self.assertEqual(report["summary"]["entry_status"]["only_live"], 1)
        self.assertEqual(report["summary"]["entry_status"]["only_repo"], 1)
        self.assertEqual(report["summary"]["entry_status"]["missing"], 1)
        self.assertEqual(report["summary"]["drifted_entries"], 2)

        # A fixture where the only issue is a manifest path absent in both is
        # not drift (exit 0) but is still reported separately.
        self.fx.manifest("gone.txt")
        proc2, report2 = self.fx.run_json()
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        self.assertFalse(report2["summary"]["drift"])
        self.assertEqual(report2["summary"]["entry_status"]["missing"], 1)
        human = self.fx.run()
        self.assertEqual(human.returncode, 0)
        self.assertIn("Missing", human.stdout)
        self.assertIn("absent in both", human.stdout)

    def test_directory_recursion_statuses_and_symlinks(self):
        self.fx.manifest("proj/my dir", "dirlink")
        base_live = self.fx.home / "proj" / "my dir"
        base_repo = self.fx.repo_home / "proj" / "my dir"

        # Identical leaf and modified text leaf.
        write(base_live / "same.txt", "same\n")
        write(base_repo / "same.txt", "same\n")
        write(base_live / "changed.txt", "new content\n")
        write(base_repo / "changed.txt", "old content\n")

        # Only-live leaf (including a nested new directory) and empty live dir.
        write(base_live / "newdir" / "added.txt", "added\n")
        (base_live / "empty-live").mkdir()

        # Only-repo leaf (including an empty repo dir).
        write(base_repo / "old" / "removed.txt", "removed\n")
        (base_repo / "empty-repo").mkdir()

        # Type mismatch: live regular file where repo has a directory.  The
        # repo directory's children must NOT be reported individually.
        write(base_live / "clash", "live file\n")
        write(base_repo / "clash" / "inside.txt", "repo child\n")

        # Symlink target mismatch inside the tree.
        self.fx.live_link("proj/my dir/link", "target-live")
        self.fx.repo_link("proj/my dir/link", "target-repo")

        # Both sides have the same directory symlink; it must be compared as a
        # single leaf and never traversed (external target contains files).
        outside = self.fx.root / "outside-dir"
        write(outside / "secret.txt", "must not be read\n")
        self.fx.live_link("dirlink", str(outside))
        self.fx.repo_link("dirlink", str(outside))

        # .git anywhere in the tree is skipped.
        write(base_live / ".git" / "live-only", "x")
        write(base_repo / ".git" / "repo-only", "y")

        proc, report = self.fx.run_json()
        self.assertEqual(proc.returncode, 1, proc.stderr)

        entry = entry_by_path(report, "proj/my dir")
        self.assertEqual(entry["status"], "modified")
        changes = change_paths(entry)
        expected_paths = {
            "proj/my dir/changed.txt",
            "proj/my dir/newdir/added.txt",
            "proj/my dir/empty-live",
            "proj/my dir/old/removed.txt",
            "proj/my dir/empty-repo",
            "proj/my dir/clash",
            "proj/my dir/link",
        }
        self.assertEqual(set(changes), expected_paths)

        changed = changes["proj/my dir/changed.txt"]
        self.assertEqual(changed["status"], "modified")
        self.assertEqual(changed["reason"], "content")

        added = changes["proj/my dir/newdir/added.txt"]
        self.assertEqual(added["status"], "only-live")
        self.assertEqual(added["reason"], "added-live")
        self.assertEqual(added["live_type"], "file")

        empty_live = changes["proj/my dir/empty-live"]
        self.assertEqual(empty_live["status"], "only-live")
        self.assertEqual(empty_live["kind"], "dir")

        removed = changes["proj/my dir/old/removed.txt"]
        self.assertEqual(removed["status"], "only-repo")
        self.assertEqual(removed["reason"], "missing-live")

        empty_repo = changes["proj/my dir/empty-repo"]
        self.assertEqual(empty_repo["status"], "only-repo")
        self.assertEqual(empty_repo["kind"], "dir")

        clash = changes["proj/my dir/clash"]
        self.assertEqual(clash["status"], "modified")
        self.assertEqual(clash["reason"], "type-mismatch")
        self.assertEqual(clash["live_type"], "file")
        self.assertEqual(clash["repo_type"], "dir")
        self.assertNotIn("proj/my dir/clash/inside.txt", changes)

        link = changes["proj/my dir/link"]
        self.assertEqual(link["status"], "modified")
        self.assertEqual(link["reason"], "symlink-target")
        self.assertEqual(link["live_target"], "target-live")
        self.assertEqual(link["repo_target"], "target-repo")

        # Same-target directory symlink is identical and not traversed.
        dirlink = entry_by_path(report, "dirlink")
        self.assertEqual(dirlink["status"], "identical")
        self.assertEqual(dirlink["live_type"], "symlink")
        self.assertEqual(dirlink["changes"], [])
        self.assertNotIn("secret.txt", json.dumps(report))

        # Identical leaves counted: same.txt + dirlink.
        self.assertEqual(entry["counts"]["identical"], 1)
        self.assertEqual(entry["counts"]["modified"], 3)
        self.assertEqual(entry["counts"]["only_live"], 2)
        self.assertEqual(entry["counts"]["only_repo"], 2)

    def test_top_level_symlink_identical_and_type_mismatch(self):
        self.fx.manifest("same-link", "type-clash")
        self.fx.live_link("same-link", "../shared/target")
        self.fx.repo_link("same-link", "../shared/target")
        self.fx.live_link("type-clash", "some-target")
        self.fx.repo_file("type-clash", "regular repo file\n")

        proc, report = self.fx.run_json()
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(entry_by_path(report, "same-link")["status"], "identical")
        clash = entry_by_path(report, "type-clash")
        self.assertEqual(clash["status"], "modified")
        change = clash["changes"][0]
        self.assertEqual(change["reason"], "type-mismatch")
        self.assertEqual(change["live_type"], "symlink")
        self.assertEqual(change["repo_type"], "file")

    def test_manifest_paths_with_spaces_and_custom_manifest(self):
        # Initially the path is identical.
        self.fx.manifest("projects/cachy scripts")
        self.fx.live("projects/cachy scripts/tool one.sh", "echo one\n")
        self.fx.repo_file("projects/cachy scripts/tool one.sh", "echo one\n")
        proc, report = self.fx.run_json()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(entry_by_path(report, "projects/cachy scripts")["status"], "identical")

        # Modify the live copy; the path with spaces must still be reported.
        self.fx.live("projects/cachy scripts/tool one.sh", "echo changed\n")
        proc2, report2 = self.fx.run_json()
        self.assertEqual(proc2.returncode, 1)
        entry = entry_by_path(report2, "projects/cachy scripts")
        self.assertEqual(entry["status"], "modified")
        self.assertEqual(entry["changes"][0]["path"], "projects/cachy scripts/tool one.sh")

        # --manifest allows a manifest stored outside the repository.
        alt_manifest = self.fx.root / "custom manifest.txt"
        write(alt_manifest, "# custom\nprojects/cachy scripts\n")
        proc3 = self.fx.run("--manifest", str(alt_manifest))
        self.assertEqual(proc3.returncode, 1, proc3.stderr)
        self.assertIn("/custom manifest.txt", proc3.stdout)

    def test_json_output_shape_and_quiet_interaction(self):
        self.fx.manifest(".bashrc", "new.txt")
        self.fx.live(".bashrc", "live\n")
        self.fx.repo_file(".bashrc", "repo\n")
        self.fx.live("new.txt", "only live\n")

        proc, report = self.fx.run_json()
        self.assertEqual(proc.returncode, 1, proc.stderr)
        expected_top = {
            "tool",
            "version",
            "home",
            "repo",
            "manifest",
            "dry_run",
            "entries",
            "summary",
            "errors",
            "sync",
        }
        self.assertEqual(set(report), expected_top)
        self.assertEqual(report["tool"], "dotfiles-drift")
        self.assertEqual(report["version"], "1.0.0")
        self.assertEqual(report["home"], str(self.fx.home))
        self.assertEqual(report["repo"], str(self.fx.repo))
        self.assertEqual(report["manifest"], str(self.fx.repo / "manifest.txt"))
        self.assertFalse(report["dry_run"])
        self.assertIsInstance(report["entries"], list)
        self.assertEqual(set(report["summary"]), {
            "entries",
            "entry_status",
            "changes",
            "sizes",
            "drift",
            "drifted_entries",
        })
        self.assertEqual(
            set(report["summary"]["entry_status"]),
            {"identical", "modified", "only_live", "only_repo", "missing", "error", "special"},
        )
        self.assertEqual(
            set(report["summary"]["changes"]),
            {"identical", "modified", "only_live", "only_repo", "special"},
        )
        self.assertIsInstance(report["summary"]["drift"], bool)
        self.assertEqual(report["errors"], [])
        self.assertFalse(report["sync"]["enabled"])
        self.assertEqual(report["sync"]["actions"], [])

        for entry in report["entries"]:
            self.assertEqual(
                set(entry),
                {"path", "status", "live_type", "repo_type", "counts", "sizes", "changes"},
            )
            self.assertEqual(
                set(entry["counts"]),
                {"identical", "modified", "only_live", "only_repo", "special"},
            )
            self.assertEqual(set(entry["sizes"]), {"live", "repo"})
        modified_change = entry_by_path(report, ".bashrc")["changes"][0]
        for key in (
            "path",
            "status",
            "reason",
            "live_type",
            "repo_type",
            "live_size",
            "repo_size",
            "live_sha256",
            "repo_sha256",
        ):
            self.assertIn(key, modified_change)

        # --quiet only trims human detail; --json still emits the full report.
        q_proc, q_report = self.fx.run_json("--quiet")
        self.assertEqual(q_proc.returncode, 1)
        self.assertEqual(q_report, report)

        human_q = self.fx.run("--quiet", "--diff")
        self.assertEqual(human_q.returncode, 1)
        self.assertIn("Summary:", human_q.stdout)
        self.assertIn("Changes:", human_q.stdout)
        self.assertIn("Sizes:", human_q.stdout)
        self.assertIn("Drift detected.", human_q.stdout)
        self.assertNotIn(".bashrc", human_q.stdout)
        self.assertNotIn("--- repo/", human_q.stdout)
        self.assertNotIn("== ", human_q.stdout)

    # -- sync ---------------------------------------------------------------

    def test_sync_dry_run_and_apply_preserve_live_and_repo_only(self):
        self.fx.manifest(
            ".bashrc",
            ".local/bin/tool.sh",
            "projects/cachy scripts",
            "repo-only",
            "links/current",
            "dirnew",
            "empty-new",
            "replace-me",
        )
        # Modified regular file; live copy has executable mode + known mtime.
        self.fx.live(".bashrc", "export LIVE=1\n", mode=0o640)
        self.fx.repo_file(".bashrc", "export REPO=1\n", mode=0o600)
        os.utime(self.fx.home / ".bashrc", (1700000000, 1700000000))

        # Only-live executable script.
        self.fx.live(".local/bin/tool.sh", "#!/bin/sh\necho live\n", mode=0o750)
        # Only-live directory containing a file with spaces and a symlink.
        self.fx.live("projects/cachy scripts/new file.txt", "with spaces\n")
        self.fx.live_link("projects/cachy scripts/newlink", "new file.txt")
        # Only in repo: must survive dry-run and apply untouched.
        self.fx.repo_file("repo-only/keep.txt", "do not delete me\n")
        # (Existing repo-only content is intentionally never removed.)
        # Symlink target mismatch.
        self.fx.live_link("links/current", "live-target")
        self.fx.repo_link("links/current", "old-target")
        # Only-live directory tree plus an empty directory.
        self.fx.live("dirnew/nested/deep.txt", "deep\n")
        self.fx.live_dir("empty-new")
        # Type mismatch: repo has a symlink where live has a regular file.
        self.fx.live("replace-me", "now a file\n")
        self.fx.repo_link("replace-me", "was-a-symlink")

        live_before = snapshot(self.fx.home)
        repo_before = snapshot(self.fx.repo_home)

        # Dry-run: report exact actions, touch nothing.
        dry_proc, dry_report = self.fx.run_json("--sync", "--dry-run")
        self.assertEqual(dry_proc.returncode, 1, dry_proc.stderr)
        self.assertTrue(dry_report["dry_run"])
        self.assertTrue(dry_report["sync"]["enabled"])
        self.assertTrue(dry_report["sync"]["dry_run"])
        self.assertEqual(dry_report["sync"]["errors"], [])
        actions = dry_report["sync"]["actions"]
        self.assertTrue(actions)
        self.assertTrue(all(a["status"] == "dry-run" for a in actions))
        self.assertTrue(all(a.get("destination") for a in actions))
        ops = {a["op"] for a in actions}
        self.assertTrue({"copy", "symlink", "mkdir", "replace-file"} <= ops)
        # All planned copy/symlink sources are live paths and destinations repo paths.
        for action in actions:
            self.assertTrue(action["destination"].startswith(str(self.fx.repo_home)))
            if action["op"] != "mkdir":
                self.assertTrue(action["source"].startswith(str(self.fx.home)))
        # Dry run must not change live or repo bytes/modes/mtimes.
        self.assertEqual(snapshot(self.fx.home), live_before)
        self.assertEqual(snapshot(self.fx.repo_home), repo_before)

        # Human dry-run output marks every action as dry-run.
        dry_human = self.fx.run("--sync", "--dry-run")
        self.assertEqual(dry_human.returncode, 1)
        self.assertIn("[dry-run] copy", dry_human.stdout)
        self.assertIn("Sync:", dry_human.stdout)
        self.assertEqual(snapshot(self.fx.repo_home), repo_before)

        # Apply: repo gets live changes; repo-only and live stay untouched.
        apply_proc, apply_report = self.fx.run_json("--sync")
        self.assertEqual(apply_proc.returncode, 1, apply_proc.stderr)  # repo-only drift remains
        self.assertFalse(apply_report["dry_run"])
        self.assertEqual(apply_report["sync"]["errors"], [])
        self.assertTrue(all(a["status"] == "done" for a in apply_report["sync"]["actions"]))
        self.assertEqual(snapshot(self.fx.home), live_before)

        # Modified file content + metadata preserved via copy2.
        self.assertEqual((self.fx.repo_home / ".bashrc").read_text(), "export LIVE=1\n")
        self.assertEqual(stat.S_IMODE(os.lstat(self.fx.repo_home / ".bashrc").st_mode), 0o640)
        self.assertEqual(int(os.lstat(self.fx.repo_home / ".bashrc").st_mtime), 1700000000)

        # Only-live executable copied with its mode.
        tool_repo = self.fx.repo_home / ".local/bin/tool.sh"
        self.assertEqual(tool_repo.read_text(), "#!/bin/sh\necho live\n")
        self.assertTrue(os.access(tool_repo, os.X_OK))

        # Paths with spaces, nested tree, new symlink, empty directory.
        self.assertEqual(
            (self.fx.repo_home / "projects/cachy scripts/new file.txt").read_text(),
            "with spaces\n",
        )
        self.assertTrue(os.path.islink(self.fx.repo_home / "projects/cachy scripts/newlink"))
        self.assertEqual(
            os.readlink(self.fx.repo_home / "projects/cachy scripts/newlink"), "new file.txt"
        )
        self.assertEqual((self.fx.repo_home / "dirnew/nested/deep.txt").read_text(), "deep\n")
        self.assertTrue((self.fx.repo_home / "empty-new").is_dir())

        # Symlink target replaced, repo file type-mismatch replaced by live file.
        self.assertTrue(os.path.islink(self.fx.repo_home / "links/current"))
        self.assertEqual(os.readlink(self.fx.repo_home / "links/current"), "live-target")
        replace_me = self.fx.repo_home / "replace-me"
        self.assertFalse(os.path.islink(replace_me))
        self.assertEqual(replace_me.read_text(), "now a file\n")

        # Repo-only content was never deleted.
        self.assertEqual((self.fx.repo_home / "repo-only/keep.txt").read_text(), "do not delete me\n")
        self.assertIn("repo-only/keep.txt", apply_report["sync"]["untouched_repo_only"])

        # A later scan shows only the preserved repo-only drift.
        scan_proc, scan_report = self.fx.run_json()
        self.assertEqual(scan_proc.returncode, 1)
        self.assertEqual(scan_report["summary"]["changes"]["modified"], 0)
        self.assertEqual(scan_report["summary"]["changes"]["only_live"], 0)
        self.assertEqual(scan_report["summary"]["changes"]["only_repo"], 1)
        self.assertEqual(entry_by_path(scan_report, "repo-only")["status"], "only-repo")

    def test_sync_reaches_clean_state_when_no_repo_only(self):
        self.fx.manifest(".bashrc", "new.txt", "tree")
        self.fx.live(".bashrc", "live version\n")
        self.fx.repo_file(".bashrc", "old version\n")
        self.fx.live("new.txt", "new\n")
        self.fx.live("tree/a/b.txt", "nested\n")
        self.fx.live_link("tree/link", "a/b.txt")

        live_before = snapshot(self.fx.home)
        proc = self.fx.run("--sync", "--quiet")
        self.assertEqual(proc.returncode, 1, proc.stderr)  # drift at time of scan
        self.assertIn("Sync: 4 planned, 4 applied", proc.stdout)
        self.assertEqual(snapshot(self.fx.home), live_before)

        # After sync, a fresh scan reports no drift and exits 0.
        clean = self.fx.run()
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.assertIn("No drift detected.", clean.stdout)
        self.assertTrue(os.path.islink(self.fx.repo_home / "tree/link"))
        self.assertEqual(os.readlink(self.fx.repo_home / "tree/link"), "a/b.txt")

    def test_sync_type_mismatch_cases_and_symlink_not_followed(self):
        # 1) Live symlink vs repo file -> repo becomes a symlink.
        # 2) Live directory vs repo file -> repo becomes a directory tree.
        # 3) Live file vs repo directory -> unsafe, skipped, repo dir preserved.
        outside = self.fx.root / "outside"
        victim = write(outside / "victim.txt", "keep outside intact\n")

        self.fx.manifest("as-symlink", "as-dir", "conflict", "overwrite-link")
        self.fx.live_link("as-symlink", "/some/live/target")
        self.fx.repo_file("as-symlink", "repo regular file\n")
        self.fx.live("as-dir/a.txt", "inside live dir\n")
        self.fx.live_link("as-dir/link", "a.txt")
        self.fx.repo_file("as-dir", "repo file to be replaced\n")
        self.fx.live("conflict", "live file\n")
        self.fx.repo_file("conflict/old.txt", "repo-only child must survive\n")
        # Repo destination is a symlink pointing outside the repo.  Syncing a
        # live regular file must replace the link, not write through it.
        self.fx.live("overwrite-link", "replacement content\n")
        self.fx.repo_link("overwrite-link", str(victim))

        live_before = snapshot(self.fx.home)
        victim_before = (victim.read_text(), os.lstat(victim).st_mtime_ns)

        proc, report = self.fx.run_json("--sync")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(snapshot(self.fx.home), live_before)
        self.assertEqual(report["sync"]["errors"], [])

        # Live symlink replaced repo file with a symlink.
        as_symlink = self.fx.repo_home / "as-symlink"
        self.assertTrue(os.path.islink(as_symlink))
        self.assertEqual(os.readlink(as_symlink), "/some/live/target")

        # Live directory replaced repo file, including nested file + symlink.
        as_dir = self.fx.repo_home / "as-dir"
        self.assertTrue(as_dir.is_dir() and not as_dir.is_symlink())
        self.assertEqual((as_dir / "a.txt").read_text(), "inside live dir\n")
        self.assertTrue(os.path.islink(as_dir / "link"))
        self.assertEqual(os.readlink(as_dir / "link"), "a.txt")

        # Live file vs repo directory is skipped: no deletion inside repo.
        conflict = self.fx.repo_home / "conflict"
        self.assertTrue(conflict.is_dir())
        self.assertEqual((conflict / "old.txt").read_text(), "repo-only child must survive\n")
        skipped = {item["path"]: item["reason"] for item in report["sync"]["skipped"]}
        self.assertIn("conflict", skipped)
        self.assertIn("refusing to delete repo directory", skipped["conflict"])

        # Symlink destination was unlinked, not followed to the outside victim.
        overwrite = self.fx.repo_home / "overwrite-link"
        self.assertFalse(os.path.islink(overwrite))
        self.assertEqual(overwrite.read_text(), "replacement content\n")
        self.assertEqual(victim.read_text(), victim_before[0])
        self.assertEqual(os.lstat(victim).st_mtime_ns, victim_before[1])

    def test_special_files_reported_and_not_synced(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("os.mkfifo not available on this platform")
        self.fx.manifest("pipe", "same-pipe")
        try:
            os.mkfifo(self.fx.home / "pipe")
            os.mkfifo(self.fx.home / "same-pipe")
            os.mkfifo(self.fx.repo_home / "same-pipe")
        except OSError as exc:
            self.skipTest(f"cannot create FIFO fixture: {exc}")

        proc, report = self.fx.run_json("--sync")
        # FIFO only in live counts as only-live drift, reported as special.
        self.assertEqual(proc.returncode, 1, proc.stderr)
        pipe = entry_by_path(report, "pipe")
        self.assertEqual(pipe["status"], "only-live")
        self.assertEqual(pipe["changes"][0]["reason"], "special-file")
        self.assertEqual(pipe["changes"][0]["live_type"], "fifo")
        self.assertEqual(pipe["counts"]["special"], 1)

        # FIFO present identically on both sides is reported as special entry,
        # not silently treated as an identical regular file.
        same = entry_by_path(report, "same-pipe")
        self.assertEqual(same["status"], "special")
        self.assertEqual(same["changes"][0]["status"], "special")

        # Sync skipped both special paths and did not create the live FIFO in repo.
        skipped = {item["path"]: item["reason"] for item in report["sync"]["skipped"]}
        self.assertIn("pipe", skipped)
        self.assertIn("same-pipe", skipped)
        self.assertIn("special file not supported", skipped["pipe"])
        self.assertFalse(os.path.lexists(self.fx.repo_home / "pipe"))
        # Both-special paths add no sync actions at all.
        self.assertEqual(report["sync"]["actions"], [])

    # -- safety and errors --------------------------------------------------

    def test_path_traversal_and_absolute_paths_rejected(self):
        outside_file = write(self.fx.root / "outside.txt", "untouched\n")
        bad_manifests = [
            "../outside.txt",
            "a/../../outside.txt",
            "/etc/passwd",
            "foo/../bar",
            "..",
            ".",
            "sub/../../../outside.txt",
        ]
        for bad in bad_manifests:
            with self.subTest(bad=bad):
                self.fx.manifest(bad)
                before_repo = snapshot(self.fx.repo_home)
                proc = self.fx.run("--sync")
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn("error:", proc.stderr)
                self.assertIn("invalid manifest", proc.stderr)
                self.assertEqual(outside_file.read_text(), "untouched\n")
                self.assertEqual(snapshot(self.fx.repo_home), before_repo)
                self.assertEqual(proc.stdout, "")

    def test_symlinked_parent_escape_rejected(self):
        outside_dir = self.fx.root / "outside-dir"
        write(outside_dir / "file.txt", "outside content\n")

        # Live side: manifest path traverses a home symlink to outside.
        os.symlink(outside_dir, self.fx.home / "escape")
        self.fx.manifest("escape/file.txt")
        proc = self.fx.run("--sync")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("outside", proc.stderr)
        self.assertFalse(os.path.lexists(self.fx.repo_home / "escape"))

        # Repo side: repo/home contains a symlink parent pointing outside.
        os.unlink(self.fx.home / "escape")
        self.fx.live("safe.txt", "safe\n")
        self.fx.manifest("safe.txt")
        os.symlink(outside_dir, self.fx.repo_home / "linked")
        self.fx.manifest("linked/file.txt")
        proc2 = self.fx.run("--sync")
        self.assertEqual(proc2.returncode, 2, proc2.stdout + proc2.stderr)
        self.assertIn("outside", proc2.stderr)
        self.assertEqual((outside_dir / "file.txt").read_text(), "outside content\n")

        # A symlink *leaf* pointing outside is legal: it is compared by target
        # and never followed, so this manifest is accepted.
        self.fx.manifest("leaf-link")
        self.fx.live_link("leaf-link", str(outside_dir))
        proc3 = self.fx.run("--json")
        self.assertEqual(proc3.returncode, 1, proc3.stderr)  # only-live link
        report = json.loads(proc3.stdout)
        leaf = entry_by_path(report, "leaf-link")
        self.assertEqual(leaf["status"], "only-live")
        self.assertEqual(leaf["live_type"], "symlink")
        self.assertEqual(leaf["changes"][0]["live_target"], str(outside_dir))

    def test_missing_manifest_and_missing_dirs_error_exit_2(self):
        # Repo/home exists from fixture but manifest.txt was never written.
        proc = self.fx.run()
        self.assertEqual(proc.returncode, 2)
        self.assertIn("manifest not found", proc.stderr)

        # Missing repo directory.
        proc2 = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--repo",
                str(self.fx.root / "no-such-repo"),
                "--home",
                str(self.fx.home),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc2.returncode, 2)
        self.assertIn("repository directory does not exist", proc2.stderr)

        # Missing home directory.
        self.fx.manifest(".bashrc")
        proc3 = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--repo",
                str(self.fx.repo),
                "--home",
                str(self.fx.root / "no-such-home"),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc3.returncode, 2)
        self.assertIn("home directory does not exist", proc3.stderr)

        # Unreadable manifest path message is clear too.
        self.fx.repo.mkdir(exist_ok=True)
        proc4 = self.fx.run("--manifest", str(self.fx.root / "missing-manifest.txt"))
        self.assertEqual(proc4.returncode, 2)
        self.assertIn("manifest not found", proc4.stderr)

    def test_bad_cli_option_and_help_version(self):
        bad = self.fx.run("--definitely-not-an-option")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("unrecognized arguments", bad.stderr)

        help_proc = self.fx.run("--help")
        self.assertEqual(help_proc.returncode, 0)
        for option in (
            "--repo",
            "--home",
            "--manifest",
            "--json",
            "--quiet",
            "--diff",
            "--sync",
            "--dry-run",
            "--version",
        ):
            self.assertIn(option, help_proc.stdout)

        version = self.fx.run("--version")
        self.assertEqual(version.returncode, 0)
        self.assertEqual(version.stdout.strip(), "dotfiles-drift 1.0.0")

    def test_default_paths_use_home_environment(self):
        # Build a fake $HOME containing both live dotfiles and the default
        # ~/dotfiles repo, then invoke the CLI with no --home/--repo flags.
        fake_home = self.fx.root / "fakehome"
        repo_home = fake_home / "dotfiles" / "home"
        write(fake_home / ".bashrc", "same\n")
        write(repo_home / ".bashrc", "same\n")
        write(fake_home / "dotfiles" / "manifest.txt", ".bashrc\n")
        env = dict(os.environ)
        env["HOME"] = str(fake_home)
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--json"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["home"], str(fake_home))
        self.assertEqual(report["repo"], str(fake_home / "dotfiles"))
        self.assertEqual(report["manifest"], str(fake_home / "dotfiles" / "manifest.txt"))
        self.assertFalse(report["summary"]["drift"])

    def test_script_is_executable_with_shebang(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), "dotfiles-drift must be chmod +x")
        with open(SCRIPT, "rb") as fh:
            self.assertTrue(fh.readline().startswith(b"#!"), "script needs a shebang")

        self.fx.manifest(".bashrc")
        self.fx.live(".bashrc", "same\n")
        self.fx.repo_file(".bashrc", "same\n")
        proc = self.fx.run(direct=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("No drift detected.", proc.stdout)


if __name__ == "__main__":
    unittest.main()
