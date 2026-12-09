"""Install the skill into one chosen project, without changing machine-wide settings."""
import argparse
from pathlib import Path
import os
import shutil
import tempfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("project",type=Path)
a=p.parse_args()
src=Path(__file__).resolve().parents[1]
parent=a.project.resolve()/".agents"/"skills"
target=parent/"podcast-editorial-desk"
if target.exists():
    p.exit(1,f"A skill already exists at {target}. Choose a fresh project or move the previous version first.\n")
if src in target.parents:
    p.exit(1,"Choose a project outside the skill directory.\n")
parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(dir=parent) as tmp:
    staged=Path(tmp)/"skill"
    shutil.copytree(src,staged,ignore=shutil.ignore_patterns("__pycache__","*.pyc",".DS_Store"))
    os.rename(staged,target)
print(target/"SKILL.md")

