"""Open a local review desk with a seven-second, captioned sample clip."""

import argparse
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "skills" / "podcast-editorial-desk" / "scripts"))

from media_tools import atomic, digest_file, read
import review

WORKSPACE = ROOT / ".clip-loop-demo"
SHOW = "corner-shop-radio-demo"
MEDIA = "empty-shelf.mp4"


def seed(workspace):
    episode = read(ROOT / "examples" / "sample-catalog.json")["episodes"][0]
    first, last = episode["cues"][0], episode["cues"][-1]
    shutil.copyfile(ROOT / "examples" / "demo" / MEDIA, workspace / MEDIA)
    clip = {
        "id": "empty-shelf-v1",
        "title": "The case of the empty shelf",
        "episode": episode["title"],
        "episode_id": episode["id"],
        "start": first["start"],
        "end": last["end"],
        "opening_words": first["text"],
        "closing_words": last["text"],
        "file": MEDIA,
        "sha256": digest_file(workspace / MEDIA),
        "model": "Hand-selected demo",
        "run_id": "empty-shelf-demo",
    }
    atomic(workspace / "review.json", {"show": SHOW, "title": "Corner Shop Radio", "clips": [clip]})


def prepare():
    if not WORKSPACE.exists():
        # Publish the clip and its matching catalog together, even on concurrent launches.
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".clip-loop-demo-setup-") as scratch:
            staged = Path(scratch) / "show"
            staged.mkdir()
            seed(staged)
            try:
                staged.rename(WORKSPACE)
            except OSError:
                if not WORKSPACE.is_dir():
                    raise
    catalog = review.read_catalog(WORKSPACE)
    if catalog["show"] != SHOW:
        raise ValueError(f"{WORKSPACE} already contains a different show.")
    for clip in catalog["clips"]:
        video = review.asset(WORKSPACE, clip.get("file"), review.VIDEO_EXT)
        if not video or digest_file(video) != clip.get("sha256"):
            raise ValueError(f"The saved demo clip was changed or removed. Check the files in {WORKSPACE}.")
    if not catalog["clips"]:
        raise ValueError(f"The demo queue in {WORKSPACE} is empty.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Print the review URL without opening it.")
    parser.add_argument("--port", type=int, default=8765, help="Local port (default 8765, use 0 for any free port).")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.exit(1, "The demo requires Python 3.11 or newer.\n")
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535.")
    try:
        prepare()
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Could not open the local demo: {exc}\n")
    print(f"Demo feedback stays in {WORKSPACE}. Press Ctrl+C to stop.", flush=True)
    options = ["--workspace", str(WORKSPACE), "--port", str(args.port)]
    if args.no_browser:
        options.append("--no-browser")
    review.main(options)


if __name__ == "__main__":
    main()
