"""Install the skill into one chosen project, without changing machine-wide settings."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--skills-dir", type=Path, default=Path(".agents/skills"),
                        help="Skills directory relative to the project, or an absolute path")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    parent = (args.project / args.skills_dir).resolve()
    target = parent / "podcast-editorial-desk"
    if target.exists() or target.is_symlink():
        parser.exit(1, f"A skill already exists at {target}. Choose a fresh location or move it first.\n")
    if source in target.parents:
        parser.exit(1, "Choose a skills directory outside the source skill.\n")
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as temporary:
        staged = Path(temporary) / "skill"
        shutil.copytree(source, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
        os.rename(staged, target)
    print(target / "SKILL.md")


if __name__ == "__main__":
    main()
