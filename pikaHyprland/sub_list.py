#!/usr/bin/env python3
import os
import subprocess
import sys

from babelfish import Language
from subliminal import download_subtitles, list_subtitles, save_subtitles, scan_video


def get_label(sub):
    for attr in ("release_info", "filename", "title"):
        val = getattr(sub, attr, None)
        if val:
            return str(val)
    return str(sub)


def log(msg):
    try:
        with open("/tmp/sub_list.log", "a", encoding="utf-8") as f:
            f.write(str(msg) + "\n")
    except OSError:
        pass


def notify(title, text):
    try:
        subprocess.run(["notify-send", title, text], check=False)
    except OSError:
        pass


def main():
    log("--- sub_list.py started ---")
    log(f"Arguments: {sys.argv}")
    if len(sys.argv) < 2:
        log("No video path provided in arguments.")
        return
    video_path = sys.argv[1]
    video_dir = os.path.dirname(os.path.abspath(video_path))
    log(f"Resolved video path: {video_path}")
    log(f"Resolved video directory: {video_dir}")

    try:
        video = scan_video(video_path)
        log(f"Scan video result: {video}")
        languages = {Language("eng")}

        found_subs = list_subtitles({video}, languages)[video]
        log(f"Found subtitles count: {len(found_subs)}")
        if not found_subs:
            log("No subtitles found, showing zenity info dialog.")
            subprocess.run(["zenity", "--info", "--text", "No approximate subtitles found."], check=False)
            return

        zenity_args = [
            "zenity", "--list", "--title=Pick a Subtitle",
            "--column=ID", "--column=Provider", "--column=Release Version",
            "--print-column=1", "--width=800", "--height=500",
        ]
        for i, sub in enumerate(found_subs):
            zenity_args.extend([
                str(i),
                getattr(sub, "provider_name", "Unknown"),
                get_label(sub),
            ])

        res = subprocess.run(zenity_args, capture_output=True, text=True, check=False)
        log(f"Zenity returncode: {res.returncode}, stdout: {res.stdout.strip()}, stderr: {res.stderr.strip()}")
        if res.returncode != 0:
            log("Zenity dialog cancelled or failed.")
            return

        choice_text = res.stdout.strip().split("|", 1)[0]
        if not choice_text.isdigit() or int(choice_text) >= len(found_subs):
            log(f"Invalid subtitle selection: {res.stdout.strip()!r}")
            notify("Subtitles", "Invalid subtitle selection")
            return
        chosen_sub = found_subs[int(choice_text)]
        log(f"User chose subtitle: {chosen_sub}")

        notify("📥 Downloading...", get_label(chosen_sub))
        log("Downloading subtitle...")
        download_subtitles([chosen_sub])
        if not chosen_sub.content:
            log("Download failed.")
            notify("Subtitles", "Failed to download the selected subtitle")
            return

        log("Saving subtitle...")
        saved = save_subtitles(video, [chosen_sub], directory=video_dir)
        if not saved:
            log("Subtitle was not saved.")
            notify("Subtitles", "Subtitle could not be saved")
            return

        sub_filename = os.path.basename(saved[0].get_path(video))
        sub_path = os.path.join(video_dir, sub_filename)
        log(f"Subtitle saved successfully: {sub_path}")
        print(f"SAVED_SUBFILE:{sub_path}", flush=True)
        notify("✅ Success", f"Subtitles saved to: {video_dir}")
    except Exception as exc:
        import traceback
        log(f"EXCEPTION OCCURRED:\n{traceback.format_exc()}")
        subprocess.run(["zenity", "--error", "--text", f"Error: {exc}"], check=False)


if __name__ == "__main__":
    main()
