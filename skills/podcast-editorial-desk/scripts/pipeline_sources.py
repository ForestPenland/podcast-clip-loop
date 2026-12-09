"""Resolve podcast catalogs and publisher-provided timed transcript tracks."""
from __future__ import annotations

from datetime import timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
import json
import math
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

MAX_DOCUMENT = 32 * 1024 * 1024
NETWORK_ERRORS = (OSError, HTTPError, URLError, ValueError)


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def web_url(value):
    return isinstance(value, str) and urlsplit(value).scheme in {"http", "https"}


def safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", value):
        raise ValueError(f"Invalid episode or run identifier {value!r}")
    return value


def local_reference(workspace, path):
    path = path.resolve()
    try:
        return path.relative_to(workspace.resolve()).as_posix()
    except ValueError:
        return str(path)


def resolve_media(workspace, media):
    if not media or web_url(media):
        return None
    return (Path(workspace) / media).resolve()


def document(ref):
    if web_url(ref):
        request = Request(ref, headers={"User-Agent": "PodcastEditorialDesk/1.0 (podcast RSS and timed transcripts)"})
        with urlopen(request, timeout=20) as response:
            content = response.read(MAX_DOCUMENT + 1)
    else:
        with Path(ref).open("rb") as f:
            content = f.read(MAX_DOCUMENT + 1)
    if len(content) > MAX_DOCUMENT:
        raise ValueError("Document exceeds the 32 MiB transcript/feed limit")
    return content


def second(value):
    if isinstance(value, bool):
        raise ValueError("Invalid cue timestamp")
    if isinstance(value, str):
        fields = value.strip().replace(",", ".").split(":")
        if not 1 <= len(fields) <= 3:
            raise ValueError(f"Invalid timestamp {value!r}")
        value = sum(float(part) * 60 ** i for i, part in enumerate(reversed(fields)))
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError("Cue timestamps must be finite and nonnegative")
    return round(value, 6)


def parse_cues(payload):
    text = payload.decode("utf-8-sig").strip()
    if text.startswith(("[", "{")):
        data = json.loads(text)
        rows = data.get("cues", data.get("segments")) if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise ValueError("Expected JSON cue array, {cues:[...]} or {segments:[...]}")
    else:
        rows = []
        for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
            lines = block.strip().splitlines()
            if not lines or lines[0].startswith(("NOTE", "STYLE", "REGION")):
                continue
            time_line = next((i for i, line in enumerate(lines) if "-->" in line), None)
            if time_line is None:
                continue
            timing = lines[time_line].split("-->", 1)
            rows.append({"start": timing[0].strip(), "end": timing[1].strip().split()[0],
                         "text": unescape(re.sub(r"<[^>]+>", "", " ".join(lines[time_line+1:])))})
    cues = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Every transcript cue needs start, end, text")
        start = second(row.get("start", row.get("startTime")))
        end = second(row.get("end", row.get("endTime")))
        words = row.get("text", row.get("body"))
        if not isinstance(words, str) or not words.strip() or end <= start:
            raise ValueError("Found empty/reversed transcript cue")
        if cues and start < cues[-1]["start"]:
            raise ValueError("Transcript cues must be in source chronology")
        cues.append({"start": start, "end": end, "text": " ".join(words.split())})
    if not cues:
        raise ValueError("No timed speech cues found")
    return cues


def feed_items(url, limit):
    try:
        tree = ET.fromstring(document(url))
    except ET.ParseError as error:
        raise ValueError(f"Invalid RSS XML: {error}") from error
    rss = tree.find("channel")
    if rss is None:
        raise ValueError("Expected an RSS podcast channel")
    results, seen = [], set()
    for item in rss.findall("item"):
        enclosure_node = item.find("enclosure")
        enclosure = enclosure_node.get("url", "") if enclosure_node is not None else ""
        enclosure_type = enclosure_node.get("type", "") if enclosure_node is not None else ""
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or link or enclosure).strip()
        if not guid or guid in seen:
            continue
        seen.add(guid)
        date = (item.findtext("pubDate") or "").strip()
        try:
            date = parsedate_to_datetime(date).astimezone(timezone.utc).date().isoformat()
        except (TypeError, ValueError, OverflowError):
            pass
        tracks = []
        for node in item:
            if node.tag.rsplit("}", 1)[-1] != "transcript" or not node.get("url"):
                continue
            track_url = urljoin(str(url), node.get("url"))
            types = (node.get("type", "") + " " + urlsplit(track_url).path).lower()
            if web_url(track_url) and any(t in types for t in ("vtt", "srt", "subrip", "json")):
                tracks.append(track_url)
        results.append({"id": "ep-" + sha256(guid.encode()).hexdigest()[:16],
                        "title": (item.findtext("title") or guid).strip(), "date": date,
                        "url": link or enclosure, "enclosure": enclosure, "enclosure_type":enclosure_type,
                        "transcripts": tracks})
        if len(results) == limit:
            break
    if not results:
        raise ValueError("No identifiable episodes in this feed")
    return results


def catalog_items(path):
    data = read_json(path)
    rows = data.get("episodes") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("Catalog must contain an episodes list")
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid episode entry")
        safe_id(row.get("id"))
    # Explicit catalogs may be ordered by editorial preference. Preserve that order.
    if len({r["id"].casefold() for r in rows}) != len(rows):
        raise ValueError("Episode identifiers must be unique, ignoring case")
    return rows


def normalize(row, base, workspace):
    episode_id = safe_id(row.get("id"))
    if not isinstance(row.get("title"), str) or not row["title"].strip():
        raise ValueError(f"{episode_id} lacks a title")
    media = row.get("media") or ""
    obj = {"id": episode_id, "title": row["title"], "date": row.get("date", ""),
           "url": row.get("url", ""), "enclosure": row.get("enclosure", ""),
           "media": media if not media or web_url(media) else local_reference(workspace, base / media),
           "transcript_source": "", "cues": [], "status": "needs_transcript"}
    if row.get("enclosure_type"):
        obj["enclosure_type"] = str(row["enclosure_type"])
    if row.get("split"):
        obj["split"] = str(row["split"])
    if row.get("media_sha256"):
        value = row["media_sha256"]
        if not isinstance(value,str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
            raise ValueError(f"Invalid media_sha256 for {episode_id}")
        obj["media_sha256"] = value.lower()
    elif obj["media"]:
        local = resolve_media(workspace, obj["media"])
        if local and local.is_file():
            from media_tools import digest_file
            obj["media_sha256"] = digest_file(local)
    if row.get("media_time_offset") is not None:
        offset = float(row["media_time_offset"])
        if not math.isfinite(offset):
            raise ValueError("Invalid media_time_offset")
        obj["media_time_offset"] = offset
    if row.get("cues"):
        obj.update(cues=parse_cues(json.dumps(row["cues"], ensure_ascii=False).encode()),
                   status="ready", transcript_source=row.get("transcript_source", "catalog:inline"))
        return obj
    inputs = [row["transcript"]] if row.get("transcript") else row.get("transcripts", [])
    if not isinstance(inputs, list):
        raise ValueError(f"{episode_id} transcripts must be a list")
    problems = []
    for track in inputs:
        ref = track if web_url(track) else str((base / track).resolve())
        obj["transcript_source"] = ref if web_url(ref) else local_reference(workspace, Path(ref))
        try:
            obj["cues"] = parse_cues(document(ref))
            obj["status"] = "ready"
            return obj
        except (*NETWORK_ERRORS, UnicodeError, TypeError, IndexError) as error:
            problems.append(f"{type(error).__name__}: {error}")
    obj["reason"] = "; ".join(problems) or "No timestamped transcript supplied or advertised"
    return obj


def collect(workspace, catalog, feed, base_snapshot, overrides, limit):
    overlay = {r["id"]: r for r in catalog_items(overrides)} if overrides else {}
    if base_snapshot:
        rows = base_snapshot["episodes"][:limit]
        base = workspace
    elif catalog:
        rows = catalog_items(catalog)[:limit]
        base = Path(catalog).resolve().parent
    else:
        rows = feed_items(feed, limit)
        base = workspace
    if not rows:
        raise ValueError("No episodes to freeze")
    extras = sorted(set(overlay) - {r["id"] for r in rows})
    if extras:
        raise ValueError(f"Overrides do not match this selected inventory: {extras[:4]}")
    result = []
    for row in rows:
        change = overlay.get(row["id"])
        if base_snapshot and not change:
            result.append(row)
            continue
        if change:
            # Resolve paths at their declaring catalog, including an overlay elsewhere.
            row = dict(row)
            change = dict(change)
            anchor = Path(overrides).resolve().parent
            for key in ("media", "transcript"):
                if change.get(key) and not web_url(change[key]):
                    change[key] = str((anchor / change[key]).resolve())
            if change.get("transcripts"):
                change["transcripts"] = [track if web_url(track) else str((anchor / track).resolve())
                                         for track in change["transcripts"]]
            if change.get("transcript") or change.get("transcripts"):
                row.pop("cues", None)
                row.pop("transcript", None)
            row.update(change)
        result.append(normalize(row, base, workspace))
    return result
