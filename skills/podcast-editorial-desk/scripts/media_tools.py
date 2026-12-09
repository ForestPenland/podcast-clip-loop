"""Shared local media tools and atomic state writes."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)
            f.write("\n")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def digest_file(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextlib.contextmanager
def lock(path):
    """OS lock releases on process exit, including crashes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        if os.name == "nt":
            import msvcrt
            if not path.stat().st_size:
                file.write(b"0")
                file.flush()
            while True:
                try:
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(.1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(file, fcntl.LOCK_UN)


def executable(name, config):
    key = name.replace("-", "_")
    spec = config.get(key) or os.getenv("DESK_" + key.upper()) or name
    found = shutil.which(str(spec))
    if found:
        return str(Path(found).resolve())
    raise ValueError(f"Set {key} in desk.local.json or put {name} on PATH")


def call(cmd, cwd=None):
    result = subprocess.run([str(x) for x in cmd], cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(result.stderr.strip()[-1800:] or f"{cmd[0]} exited {result.returncode}")
    return result.stdout


def probe(path, config):
    return json.loads(call([executable("ffprobe", config), "-v", "error", "-show_format",
                            "-show_streams", "-of", "json", path]))


def settings(ws):
    data = read(ws / "desk.json") if (ws / "desk.json").is_file() else {}
    if (ws / "desk.local.json").is_file():
        data.update(read(ws / "desk.local.json"))
    for key in ("ffmpeg", "ffprobe", "whisper_cli", "ggml"):
        value = data.get(key)
        if value and (key == "ggml" or "/" in value or "\\" in value):
            data[key] = str((ws / Path(value).expanduser()).resolve())
    return data

