"""Serve one local show's review desk, or export its saved human annotations."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import secrets
import sqlite3
import tempfile
from urllib.parse import parse_qs, urlsplit
import webbrowser

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "review"
VERDICTS = {"keep", "rework", "pass"}
VIDEO_EXT = {".mp4", ".webm", ".mov", ".m4v"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
STATIC = {"/": "index.html", "/review.js": "review.js", "/review.css": "review.css"}


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def connect(workspace):
    db = sqlite3.connect(workspace / "feedback.sqlite3", timeout=15)
    db.row_factory = sqlite3.Row
    return db


def initialize(workspace):
    with closing(connect(workspace)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO settings VALUES ('blind_salt', ?)", (secrets.token_hex(24),))
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            seq INTEGER PRIMARY KEY, show TEXT NOT NULL, clip_id TEXT NOT NULL,
            reviewer_key TEXT NOT NULL, revision INTEGER NOT NULL, record TEXT NOT NULL,
            UNIQUE(show,clip_id,reviewer_key,revision))""")
        db.execute("""CREATE TABLE IF NOT EXISTS wording_reviews (
            seq INTEGER PRIMARY KEY, show TEXT NOT NULL, clip_id TEXT NOT NULL,
            reviewer_key TEXT NOT NULL, wording_version TEXT NOT NULL,
            revision INTEGER NOT NULL, record TEXT NOT NULL,
            UNIQUE(show,clip_id,reviewer_key,wording_version,revision))""")
        return db.execute("SELECT value FROM settings WHERE name='blind_salt'").fetchone()[0]


def read_catalog(workspace):
    data = json.loads((workspace / "review.json").read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("show"), str) or not data["show"].strip():
        raise ValueError("review.json needs a nonempty show identifier.")
    if not isinstance(data.get("clips"), list):
        raise ValueError("review.json needs a clips array.")
    ids = set()
    for clip in data["clips"]:
        if not isinstance(clip, dict) or not isinstance(clip.get("id"), str) or not clip["id"]:
            raise ValueError("Every clip needs a string id.")
        if clip["id"] in ids:
            raise ValueError("Each rendered clip in review.json needs a unique id across runs.")
        ids.add(clip["id"])
    return data


def asset(workspace, value, extensions):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        return None
    path = (workspace / value).resolve()
    if not path.is_relative_to(workspace) or path.suffix.lower() not in extensions or not path.is_file():
        return None
    return path


def opaque(salt, *parts):
    return hashlib.sha256(compact([salt, *parts]).encode()).hexdigest()[:32]


def textfield(value, limit, *, empty=True):
    if not isinstance(value, str) or len(value) > limit or (not empty and not value.strip()):
        raise ValueError("A text field is empty, invalid or too long.")
    return value.strip()


def episode_info(clip):
    name = clip.get("episode", "")
    if isinstance(name, dict):
        return str(name.get("title", name.get("id", ""))), str(name.get("id", ""))
    return str(name), str(clip.get("episode_id", name))


def current_reviews(db, show, reviewer):
    rows = db.execute("SELECT record FROM reviews WHERE show=? AND reviewer_key=? ORDER BY seq",
                      (show, reviewer.casefold()))
    return {vote["clip_id"]: vote for vote in (json.loads(row[0]) for row in rows)}


def public_vote(vote):
    fields = ("verdict", "note", "suggested_edit", "markers", "revision", "reviewed_at")
    return {key: vote[key] for key in fields}


@lru_cache(maxsize=512)
def media_digest(path, size, mtime_ns, ctime_ns):
    # Stat fields in the cache key invalidate the digest when a local render changes.
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def wording_identity(clip, video, verify=False):
    title = clip.get("title")
    if not video or not isinstance(title, str) or not title.strip():
        return None, None
    declared = str(clip.get("sha256", "")).lower()
    sha = declared if re.fullmatch(r"[0-9a-f]{64}", declared) else None
    if not sha or verify:
        stat = video.stat()
        actual = media_digest(video, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        if sha and sha != actual:
            raise Conflict("The video differs from the catalog fingerprint. Refresh the catalog before reviewing its headline.")
        sha = actual
    return hashlib.sha256(compact([title, sha]).encode()).hexdigest(), sha


def public_wording(record):
    return {k: record[k] for k in ("verdict", "suggested_title", "note", "revision", "reviewed_at")}


def save_wording(workspace, show, clip, video, data):
    reviewer = textfield(data.get("reviewer"), 80, empty=False)
    version, sha = wording_identity(clip, video, verify=True)
    if not version or version != data.get("wording_version"):
        raise Conflict("The headline or export changed. Reopen the current headline before reviewing it.")
    verdict = data.get("verdict")
    if verdict not in ("works", "rewrite"):
        raise ValueError("Choose Works or Needs a rewrite.")
    revision = data.get("revision")
    if type(revision) is not int or revision < 0:
        raise ValueError("Missing headline review revision.")
    choice = dict(verdict=verdict, note=textfield(data.get("note", ""), 8000),
                  suggested_title=textfield(data.get("suggested_title", ""), 500))
    key = (show, clip["id"], reviewer.casefold(), version)
    with closing(connect(workspace)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT record FROM wording_reviews
            WHERE show=? AND clip_id=? AND reviewer_key=? AND wording_version=?
            ORDER BY revision DESC LIMIT 1""", key).fetchone()
        previous = json.loads(row[0]) if row else {}
        if previous and all(previous[k] == v for k, v in choice.items()):
            return public_wording(previous)
        if revision != previous.get("revision", 0):
            raise Conflict("Another tab saved a headline review. Reload it before making this change.")
        episode, episode_id = episode_info(clip)
        record = {
            "show": show, "clip_id": clip["id"], "reviewer": reviewer, "reviewer_type": "human",
            "title": clip["title"], "sha256": sha, "wording_version": version,
            "episode": episode, "episode_id": episode_id, "source_url": clip.get("source_url", ""),
            "candidate_id": clip.get("candidate_id", clip["id"]), "run_id": clip.get("run_id", ""),
            "model": clip.get("model", ""), "split": clip.get("split") or "unassigned",
            "revision": revision + 1, "reviewed_at": datetime.now(timezone.utc).isoformat(), **choice,
        }
        for k in ("snapshot_id", "profile_version"):
            if k in clip:
                record[k] = clip[k]
        db.execute("""INSERT INTO wording_reviews(show,clip_id,reviewer_key,wording_version,revision,record)
            VALUES (?,?,?,?,?,?)""", (*key, revision + 1, compact(record)))
        return public_wording(record)


def same_export(vote, clip):
    return not vote.get("sha256") or not clip.get("sha256") or vote["sha256"] == clip["sha256"]


class Conflict(ValueError):
    pass


def save_vote(workspace, show, clip, data):
    reviewer = textfield(data.get("reviewer"), 80, empty=False)
    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        raise ValueError("Choose Keep, Rework or Pass.")
    revision = data.get("revision")
    if type(revision) is not int or revision < 0:
        raise ValueError("Missing review revision.")
    markers = data.get("markers", [])
    if not isinstance(markers, list) or len(markers) > 100:
        raise ValueError("Each clip accepts up to 100 time notes.")
    cleaned = []
    for mark in markers:
        sec = mark.get("time") if isinstance(mark, dict) else None
        if type(sec) not in (int, float) or not math.isfinite(sec) or not 0 <= sec <= 7*86400:
            raise ValueError("Invalid time note.")
        cleaned.append({"time": round(sec, 3), "text": textfield(mark.get("text"), 2000, empty=False)})
    note = textfield(data.get("note", ""), 8000)
    edit = textfield(data.get("suggested_edit", ""), 8000)
    choice = dict(verdict=verdict, note=note, suggested_edit=edit, markers=cleaned)
    with closing(connect(workspace)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("""SELECT revision,record FROM reviews WHERE show=? AND clip_id=? AND reviewer_key=?
            ORDER BY revision DESC LIMIT 1""", (show, clip["id"], reviewer.casefold())).fetchone()
        latest = old["revision"] if old else 0
        matches = False
        if old:
            previous = json.loads(old["record"])
            matches = same_export(previous, clip)
            if matches and all(previous[k] == v for k, v in choice.items()):
                return public_vote(previous)
        if revision != (latest if matches else 0):
            raise Conflict("This review changed in another tab. Reload the saved review before editing it.")
        episode, episode_id = episode_info(clip)
        record = {
            "show": show, "clip_id": clip["id"], "reviewer": reviewer, "reviewer_type": "human",
            **choice, "revision": latest + 1, "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "marker_clock": "seconds from the start of this exported clip",
            "title": clip.get("title", ""), "episode": episode, "episode_id": episode_id,
            "source_url": clip.get("source_url", ""), "model": clip.get("model", ""),
            "run_id": clip.get("run_id", ""), "candidate_id": clip.get("candidate_id", clip["id"]),
            "split": clip.get("split") or "unassigned",
        }
        for key in ("snapshot_id", "profile_version", "source_in", "source_out", "sha256",
                    "opening_words", "closing_words", "source_clock", "source_segments"):
            if key in clip:
                record[key] = clip[key]
        for output, source in (("source_in", "start"), ("source_out", "end")):
            if output not in record and source in clip:
                record[output] = clip[source]
        db.execute("INSERT INTO reviews(show,clip_id,reviewer_key,revision,record) VALUES (?,?,?,?,?)",
                   (show, clip["id"], reviewer.casefold(), latest + 1, compact(record)))
        return public_vote(record)


def export_feedback(workspace):
    workspace = Path(workspace).resolve()
    data = read_catalog(workspace)
    initialize(workspace)
    with closing(connect(workspace)) as db:
        db.execute("BEGIN")
        history = [json.loads(row[0]) for row in db.execute(
            "SELECT record FROM reviews WHERE show=? ORDER BY seq", (data["show"],))]
        wording_history = [json.loads(row[0]) for row in db.execute(
            "SELECT record FROM wording_reviews WHERE show=? ORDER BY seq", (data["show"],))]
    latest = {(r["clip_id"], r["reviewer"].casefold()): r for r in history}
    wording_latest = {(r["clip_id"], r["reviewer"].casefold(), r["wording_version"]): r for r in wording_history}
    return {"schema_version": 1, "show": data["show"], "title": data.get("title", data["show"]),
            "feedback": list(latest.values()), "history": history,
            "wording_feedback": list(wording_latest.values()), "wording_history": wording_history}


class DeskHandler(BaseHTTPRequestHandler):
    server_version = "EditorialDesk"

    def log_message(self, fmt, *args):
        pass

    def reply(self, data, status=200, mime="application/json; charset=utf-8", headers=None):
        body = data if isinstance(data, bytes) else compact(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        super().end_headers()

    def origin_ok(self, mutation=False):
        host = self.headers.get("Host", "")
        valid = (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")
        origin = self.headers.get("Origin")
        return (host in valid and self.headers.get("Sec-Fetch-Site") != "cross-site"
                and (origin is None or origin == "http://" + host)
                and (not mutation or self.headers.get("X-Desk-Request") == "review"))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def dispatch(self, mutation):
        try:
            if not self.origin_ok(mutation):
                return self.reply({"error": "Local review desk requests only."}, 403)
            uri = urlsplit(self.path)
            if not mutation and uri.path in STATIC:
                path = ASSETS / STATIC[uri.path]
                return self.reply(path.read_bytes(), mime=(mimetypes.guess_type(path.name)[0] or "text/plain")+"; charset=utf-8")
            workspace = self.server.workspace
            data = read_catalog(workspace)
            show = data["show"]
            salt = self.server.blind_salt
            items = {opaque(salt, show, c["id"], c.get("sha256", "")): c for c in data["clips"]}
            if mutation:
                if uri.path not in ("/api/vote", "/api/wording"):
                    return self.reply({"error": "Unknown endpoint."}, 404)
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 524288 or self.headers.get_content_type() != "application/json":
                    return self.reply({"error": "Expected a JSON review."}, 400)
                vote = json.loads(self.rfile.read(length))
                if not isinstance(vote, dict) or not isinstance(vote.get("key"), str):
                    raise ValueError("Invalid clip selection.")
                item = items.get(vote["key"])
                if item is None:
                    if uri.path == "/api/wording":
                        raise Conflict("The clip or export changed. Reload the queue before reviewing its headline.")
                    return self.reply({"error": "Clip is no longer in this queue."}, 404)
                video = asset(workspace, item.get("file"), VIDEO_EXT)
                if not video:
                    return self.reply({"error": "The clip's local media is unavailable."}, 422)
                if uri.path == "/api/wording":
                    return self.reply(save_wording(workspace, show, item, video, vote))
                return self.reply(save_vote(workspace, show, item, vote))
            q = parse_qs(uri.query, max_num_fields=10)
            who = textfield(q.get("reviewer", [""])[0], 80)
            if uri.path == "/api/export":
                if not who:
                    raise ValueError("Choose a reviewer to export.")
                result = export_feedback(workspace)
                for name in ("feedback", "history", "wording_feedback", "wording_history"):
                    result[name] = [r for r in result[name] if r["reviewer"].casefold() == who.casefold()]
                return self.reply(result, headers={"Content-Disposition": 'attachment; filename="editorial-feedback.json"'})
            if uri.path in ("/api/queue", "/api/reveal"):
                with closing(connect(workspace)) as db:
                    votes = current_reviews(db, show, who)
                    wording = {(r[0], r[1]): public_wording(json.loads(r[2]))
                               for r in db.execute("""SELECT clip_id,wording_version,record FROM wording_reviews
                                   WHERE show=? AND reviewer_key=? ORDER BY seq""", (show, who.casefold()))}
                if uri.path == "/api/reveal":
                    clip = items.get(q.get("key", [""])[0])
                    vote = votes.get(clip["id"]) if clip else None
                    if vote is None or not same_export(vote, clip):
                        return self.reply({"error": "Save your decision before revealing the model."}, 403)
                    return self.reply({"model": clip.get("model", ""), "run_id": clip.get("run_id", "")})
                sequence = sorted(items, key=lambda k: opaque(salt, who.casefold(), k))
                clips = []
                for key in sequence:
                    c = items[key]
                    video = asset(workspace, c.get("file"), VIDEO_EXT)
                    poster = self.poster(c)
                    v = votes.get(c["id"])
                    version, _ = wording_identity(c, video)
                    saved_wording = wording.get((c["id"], version))
                    if saved_wording:
                        try:
                            wording_identity(c, video, verify=True)
                        except Conflict:
                            version = saved_wording = None
                    clips.append({"key": key, "title": c.get("title") or "Untitled cut",
                        "wording_version": version, "wording": saved_wording,
                        "episode": episode_info(c)[0], "date": c.get("date", ""),
                        "media": "/media/"+key if video else None, "poster": "/poster/"+key if poster else None,
                        "vote": public_vote(v) if v and same_export(v, c) else None})
                return self.reply({"show": show, "title": data.get("title") or show, "clips": clips,
                                   "has_feedback": bool(votes or wording)})
            prefix, _, key = uri.path.strip("/").partition("/")
            c = items.get(key)
            if c and prefix in ("media", "poster"):
                path = self.poster(c) if prefix == "poster" else asset(workspace, c.get("file"), VIDEO_EXT)
                if path:
                    return self.send_media(path)
            return self.reply({"error":"File or route unavailable."}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Conflict as exc:
            self.reply({"error": str(exc)}, 409)
        except (ValueError, TypeError, UnicodeError) as exc:
            self.reply({"error": str(exc)}, 400)
        except (OSError, sqlite3.Error):
            self.reply({"error": "The desk could not read or save its workspace. Check review.json and folder permissions."}, 500)

    def poster(self, clip):
        file = clip.get("file")
        value = clip.get("poster")
        if not value and isinstance(file, str) and Path(file).name:
            value = str(Path(file).with_suffix(".jpg"))
        return asset(self.server.workspace, value, IMAGE_EXT)

    def send_media(self, path):
        with path.open("rb") as fp:
            size = os.fstat(fp.fileno()).st_size
            start, end = 0, size-1
            requested = self.headers.get("Range")
            if requested:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested.strip())
                if not match or not any(match.groups()):
                    return self.reply(b"", 416, headers={"Content-Range":f"bytes */{size}"})
                left, right = match.groups()
                if left:
                    start, end = int(left), min(int(right), end) if right else end
                else:
                    start = max(0, size - int(right))
                if start > end or start >= size:
                    return self.reply(b"", 416, headers={"Content-Range":f"bytes */{size}"})
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(max(0, end-start+1)))
            if requested:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command != "HEAD":
                fp.seek(start)
                remaining = end-start+1
                while remaining > 0:
                    chunk = fp.read(min(256*1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", required=True, type=Path)
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--export", type=Path, metavar="JSON", help="Write all human decisions and revision history, then exit.")
    a = p.parse_args(argv)
    root = a.workspace.resolve()
    try:
        read_catalog(root)
        if a.export:
            target = a.export.resolve()
            if target.suffix.lower() != ".json" or target == root/"review.json":
                p.error("Choose an export JSON path distinct from review.json.")
            target.parent.mkdir(parents=True, exist_ok=True)
            data = export_feedback(root)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, delete=False) as fp:
                json.dump(data, fp, indent=2, ensure_ascii=False)
                fp.write("\n")
            os.replace(fp.name, target)
            print(f"Exported {len(data['feedback'])} clip decisions and {len(data['wording_feedback'])} headline reviews to {target}")
            return
        salt = initialize(root)
        with ThreadingHTTPServer(("127.0.0.1", a.port), DeskHandler) as server:
            server.workspace, server.blind_salt = root, salt
            url = f"http://127.0.0.1:{server.server_port}/"
            print(url, flush=True)
            if not a.no_browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    except (ValueError, OSError, sqlite3.Error) as exc:
        p.exit(1, f"Editorial Desk: {exc}\n")


if __name__ == "__main__":
    main()
