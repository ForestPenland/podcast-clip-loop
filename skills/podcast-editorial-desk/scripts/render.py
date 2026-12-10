"""Render frozen selections and register verified local MP4s with the review desk."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import textwrap

from media_tools import atomic, call, digest_file, executable, lock, probe, read, settings
from pipeline_sources import safe_id

EDITION = 2
STYLE = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Head,Arial,59,&H00FFFFFF,&H00FFFFFF,&H0015161A,&H0015161A,-1,0,0,0,100,100,0,0,1,2,0,2,90,90,0,1
Style: Sub,Arial,58,&H00FFFFFF,&H00FFFFFF,&H00202023,&H00202023,-1,0,0,0,100,100,0,0,1,4,1,2,85,85,265,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def stamp(t):
    n = round(t * 100)
    return f"{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}"


def label(text, width):
    # Fullwidth forms neutralize ASS overrides in untrusted show text.
    clean = " ".join(str(text).split()).translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))
    return r"\N".join(textwrap.wrap(clean, width, break_long_words=True, break_on_hyphens=False))


def render_one(ws, target, clip, episode, cfg, cache):
    media = episode.get("media") or clip.get("media")
    if not media or "://" in media:
        raise ValueError("Attach the local camera edition matching the frozen transcript")
    src = (ws / media).resolve()
    if not src.is_file():
        raise ValueError(f"Missing local source {src.name}")
    if src not in cache:
        cache[src] = digest_file(src), probe(src, cfg)
    sha, meta = cache[src]
    wanted = episode.get("media_sha256") or cfg.get("media_hashes", {}).get(episode["id"])
    if wanted and wanted != sha:
        raise ValueError("Camera bytes changed since source binding")
    video = next((s for s in meta["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    if not video or not any(s["codec_type"] == "audio" for s in meta["streams"]):
        raise ValueError("A camera source with original sound is required to render")
    start, end = float(clip["start"]), float(clip["end"])
    offset = float(episode.get("media_time_offset", 0))
    duration = end - start
    source_duration = meta["format"].get("duration")
    if not (math.isfinite(duration) and duration > 0 and start+offset >= -.025
            and (source_duration is None or end+offset <= float(source_duration)+.09)):
        raise ValueError("Selection outside camera clock. Supply the matching edition or verified clock offset")
    cues = clip.get("captions") or episode["cues"]
    rows = []
    for cue in cues:
        a, b = max(start, cue["start"])-start, min(end, cue["end"])-start
        if b > a:
            rows.append(f"Dialogue: 0,{stamp(a)},{stamp(b)},Sub,,0,0,0,,{label(cue['text'], 32)}")
    if not rows:
        raise ValueError("No source-aligned caption cues in selected range")
    crop = cfg.get("crops", {}).get(episode["id"])
    if crop and (not isinstance(crop, list) or len(crop) != 4 or any(type(v) != int or v < 0 for v in crop)
                 or min(crop[:2]) <= 0 or crop[2]+crop[0] > video["width"] or crop[3]+crop[1] > video["height"]):
        raise ValueError("Crops use integer [width,height,x,y] inside the source")
    tall = (crop[1]/crop[0] if crop else video["height"]/video["width"]) > 1.2
    identity = dict(cut=clip, source_sha256=sha, offset=offset, crop=crop, renderer=EDITION)
    key = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    receipt = target.with_suffix(".json")
    if receipt.exists() and target.exists():
        past = read(receipt)
        if past.get("render_key") == key and past.get("export_sha256") == digest_file(target):
            return past
        raise ValueError("Existing rendered bytes or recipe changed. Start a labeled run to preserve reviewed footage")
    ff = executable("ffmpeg", cfg)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        tmp = Path(temp)
        header = "" if tall else f"Dialogue: 1,{stamp(0)},{stamp(duration)},Head,,0,0,0,,{{\\an2\\pos(540,572)}}{label(clip['title'], 25)}\n"
        (tmp/"sub.ass").write_text(STYLE + header + "\n".join(rows), encoding="utf-8-sig")
        vf = ("crop=" + ":".join(map(str, crop)) + "," if crop else "") + (
            "scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2" if tall else
            "scale=1080:820:force_original_aspect_ratio=decrease:force_divisible_by=2")
        vf += ",pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x191A1D,setsar=1,ass=sub.ass,fps=30"
        out = tmp/"clip.mp4"
        call([ff, "-hide_banner", "-loglevel", "error", "-y", "-ss", str(max(0,start+offset)), "-i", src,
              "-t", str(duration), "-map", f"0:{video['index']}", "-map", "0:a:0", "-vf", vf, "-af",
              "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000", "-threads", "4", "-c:v", "libx264",
              "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac",
              "-b:a", "160k", "-movflags", "+faststart", out], cwd=tmp)
        info = probe(out, cfg)
        vs = next(s for s in info["streams"] if s["codec_type"] == "video")
        au = next(s for s in info["streams"] if s["codec_type"] == "audio")
        measured = float(info["format"]["duration"])
        if ((vs["width"], vs["height"], vs["codec_name"], au["codec_name"]) != (1080,1920,"h264","aac")
                or abs(measured-duration) > .16 or abs(float(au["duration"])-duration) > .22):
            raise ValueError("Encoded streams failed duration or format check")
        call([ff, "-hide_banner", "-nostats", "-loglevel", "error", "-xerror", "-i", out, "-map", "0:v:0",
              "-map", "0:a:0", "-f", "null", "-"])
        result = dict(render_key=key, source_sha256=sha, export_sha256=digest_file(out),
                      source_in=start, source_out=end, camera_offset=offset, duration=measured,
                      captions=len(rows), format="1080x1920 H.264 / AAC", full_decode=True,
                      utc=datetime.now(timezone.utc).isoformat())
        os.replace(out, target)
        atomic(receipt, result)
        return result


def checked_conform(ws, recipe, clip, cfg):
    """Accept an editor's camera cut only when its sources, export and timing verify."""
    def checked_file(item):
        if not isinstance(item, dict) or not isinstance(item.get("file"), str) or not item["file"]:
            raise ValueError("Each conform file needs a workspace path and SHA-256")
        path = (ws / item["file"]).resolve()
        if not path.is_relative_to(ws) or not path.is_file() or digest_file(path) != item.get("sha256"):
            raise ValueError(f"Conformed media is missing or changed: {path.name}")
        return path

    if (not isinstance(recipe, dict) or recipe.get("candidate") != clip["id"]
            or not isinstance(recipe.get("sources"), list) or not recipe["sources"]):
        raise ValueError("Conform needs this candidate and its recorded sources")
    for source in recipe["sources"]:
        checked_file(source)
    path = checked_file(recipe["export"])
    if any(type(recipe.get(k)) not in (int, float) for k in ("start", "end")):
        raise ValueError("Conform trim points must be numbers")
    start, end = float(recipe["start"]), float(recipe["end"])
    if not clip["start"] <= start < end <= clip["end"]:
        raise ValueError("Conform must trim within the selected transcript interval")
    expected = recipe.get("camera_duration", end - start)
    if type(expected) not in (int, float) or not math.isfinite(expected) or expected <= 0:
        raise ValueError("Conform camera duration must be a positive finite number")
    info = probe(path, cfg)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    duration = float(info["format"]["duration"])
    if (path.suffix.lower() != ".mp4" or video.get("codec_name") != "h264" or audio.get("codec_name") != "aac"
            or (video.get("width"), video.get("height")) != (1080, 1920)
            or any(abs(float(s.get("duration", 0)) - expected) > .22 for s in (audio, video))
            or abs(duration - expected) > .22):
        raise ValueError("Conformed MP4 failed the format or duration check")
    call([executable("ffmpeg", cfg), "-nostdin", "-v", "error", "-xerror", "-i", path,
          "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"])
    hashes = [s["sha256"] for s in recipe["sources"]]
    source_hash = hashes[0] if len(hashes) == 1 else hashlib.sha256("\n".join(hashes).encode()).hexdigest()
    receipt = dict(duration=duration, source_sha256=source_hash, export_sha256=recipe["export"]["sha256"])
    adjusted = dict(clip, start=start, end=end, opening_words=recipe["opening_words"], closing_words=recipe["closing_words"])
    return path, adjusted, receipt


def render(ws, run, revision=None):
    safe_id(run)
    if revision:
        safe_id(revision)
    folder = ws/"runs"/run
    meta = read(folder/"run.json")
    snapshot_id = meta.get("snapshot_id") or meta.get("snapshot")
    from pipeline import load_snapshot, verified_selections
    snapshot = load_snapshot(ws,snapshot_id)
    episodes = {e["id"]: e for e in snapshot["episodes"]}
    cfg = settings(ws)
    cache, success, pending = {}, [], []
    bindings = read(ws/"camera-bindings.json") if (ws/"camera-bindings.json").exists() else {}
    splits = {v["id"]:v["split"] for v in read(ws/"splits.json")["episodes"]} if (ws/"splits.json").exists() else {}
    for clip in verified_selections(ws,run)["clips"]:
        cid = safe_id(clip["id"])
        uid = "--".join([run,cid]+([revision] if revision else []))
        output = ws/"exports"/run
        path = (output/revision if revision else output)/(cid+".mp4")
        ep = episodes[clip["episode_id"]]
        binding = bindings.get(cid) or bindings.get(ep["id"])
        if binding and binding["episode_id"] == ep["id"]:
            ep = {**ep, **binding}
        try:
            with lock(path.with_suffix(".lock")):
                conforms = folder/"conforms"
                recipe = (conforms/revision if revision else conforms)/(cid+".json")
                if recipe.is_file():
                    path, clip, receipt = checked_conform(ws, read(recipe), clip, cfg)
                else:
                    receipt = render_one(ws, path, clip, ep, cfg, cache)
            success.append(dict(id=uid, candidate_id=cid, run_id=run, edit_revision=revision, model=meta.get("model",""),
                                file=path.relative_to(ws).as_posix(), episode=ep["title"], episode_id=ep["id"],
                                source_url=ep.get("url",""), title=clip["title"], start=clip["start"],
                                end=clip["end"], duration=receipt["duration"], split=splits.get(ep["id"],ep.get("split","")),
                                snapshot_id=snapshot_id, profile_version=snapshot["taste"]["sha256"],
                                source_in=clip["start"], source_out=clip["end"], sha256=receipt["export_sha256"],
                                opening_words=clip.get("opening_words",""),closing_words=clip.get("closing_words",""),
                                rationale=clip.get("rationale",""), source_sha256=receipt["source_sha256"]))
        except (OSError, ValueError, KeyError) as exc:
            pending.append({"candidate":cid, "episode_id":ep["id"], "reason":str(exc)})
    with lock(ws/".review-catalog.lock"):
        catalog = read(ws/"review.json") if (ws/"review.json").exists() else dict(show=cfg.get("show","show"),title=cfg.get("title","Editorial Desk"),clips=[])
        entries = {r["id"]:r for r in catalog["clips"] if r.get("run_id") != run or r.get("edit_revision") != revision}
        entries.update({r["id"]:r for r in success})
        catalog["clips"] = list(entries.values())
        atomic(ws/"review.json", catalog)
    report = dict(run=run, edit_revision=revision, ready=len(success), pending=pending)
    atomic(folder/(f"render-{revision}.json" if revision else "render-report.json"), report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    print(json.dumps(render(args.workspace.resolve(), args.run), indent=2))

