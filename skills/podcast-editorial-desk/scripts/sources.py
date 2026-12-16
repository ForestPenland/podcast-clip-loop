"""Prepare missing timing tracks from supplied camera masters or a publisher RSS enclosure."""
import argparse
import hashlib
import json
import math
import mimetypes
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from urllib.request import urlopen, Request

from media_tools import atomic, call, digest_file, executable, lock, probe, read, settings
from pipeline import load_snapshot
from pipeline_sources import parse_cues, safe_id, web_url


def enclosure(url, directory):
    if not web_url(url):
        raise ValueError("Missing publisher HTTP(S) enclosure")
    directory.mkdir(parents=True, exist_ok=True)
    tag = hashlib.sha256(url.encode()).hexdigest()[:24]
    dest = directory/(tag+".media")
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            path = Path(tmp)/"enclosure"
            with urlopen(Request(url, headers={"User-Agent":"PodcastEditorialDesk/1.0"}), timeout=40) as web, path.open("wb") as file:
                if not web_url(web.geturl()):
                    raise ValueError("Invalid enclosure redirect")
                count = 0
                while block := web.read(1024*1024):
                    count += len(block)
                    if count > 2*1024**3:
                        raise ValueError("Enclosure exceeds 2 GiB per-file limit")
                    file.write(block)
            if not path.stat().st_size:
                raise ValueError("Empty enclosure")
            os.replace(path, dest)
    return dest


def enclosure_kind(ep):
    """Use the declared type first. Older snapshots may carry only a URL."""
    url = ep.get("enclosure") or ""
    kind = (ep.get("enclosure_type") or "").split("/",1)[0].lower()
    if kind in {"audio","video"}:
        return kind
    guessed = mimetypes.guess_type(urlsplit(url).path)[0] or ""
    if guessed.split("/",1)[0] in {"audio","video"}:
        return guessed.split("/",1)[0]
    if web_url(url):
        req = Request(url,method="HEAD",headers={"User-Agent":"PodcastEditorialDesk/1.0"})
        try:
            with urlopen(req, timeout=12) as res:
                return res.headers.get_content_type().split("/",1)[0]
        except OSError:
            pass
    return "unknown"


def tidy_asr_vtt(payload):
    """Repair degenerate whisper.cpp cues without dropping or rewording speech.

    whisper.cpp occasionally emits a cue with no text or with end <= start,
    which the strict cue parser rightly rejects. Blank cues carry no speech and
    are removed. A zero-length cue with words is folded into its neighbour so
    every recognised word stays in the track in its original order.
    """
    text = payload.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    blocks = []
    for block in text.split("\n\n"):
        lines = block.strip().splitlines()
        at = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if at is None:
            continue
        start, end = (part.strip().split()[0] for part in lines[at].split("-->", 1))
        words = " ".join(" ".join(lines[at+1:]).split())
        blocks.append([start, end, words])
    seconds = lambda stamp: sum(float(p) * 60 ** i for i, p in enumerate(reversed(stamp.replace(",", ".").split(":"))))
    cues = []
    for start, end, words in blocks:
        if not words:
            continue
        if seconds(end) <= seconds(start):
            if cues:
                cues[-1][2] += " " + words
                continue
            # No earlier cue to absorb it: carry the words forward.
            cues.append([start, start, words])
            continue
        if cues and seconds(cues[-1][1]) <= seconds(cues[-1][0]):
            # A carried-forward leading fragment joins this first timed cue.
            cues[-1] = [cues[-1][0], end, cues[-1][2] + " " + words]
            continue
        cues.append([start, end, words])
    cues = [c for c in cues if seconds(c[1]) > seconds(c[0])]
    return ("WEBVTT\n\n" + "\n\n".join(f"{a} --> {b}\n{w}" for a, b, w in cues) + "\n").encode("utf-8")


def transcribe(folder, media, cfg, source_sha, clock, offset, model_cache):
    ggml = Path(cfg.get("ggml") or os.getenv("DESK_GGML","")).resolve()
    if not ggml.is_file():
        raise ValueError("Configure a local whisper.cpp ggml model in desk.local.json")
    if ggml not in model_cache:
        model_cache[ggml] = digest_file(ggml)
    language = str(cfg.get("language","en"))
    model_sha = model_cache[ggml]
    recipe = hashlib.sha256((source_sha+model_sha+language).encode()).hexdigest()
    track = folder/(recipe+".vtt")
    if not track.is_file():
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            tmp = Path(tmp)
            call([executable("ffmpeg",cfg),"-v","error","-y","-i",media,"-vn","-ac","1","-ar","16000","-c:a","pcm_s16le",tmp/"speech.wav"])
            call([executable("whisper-cli",cfg),"-m",ggml,"-l",language,"-f",tmp/"speech.wav",
                  "-ovtt","-ml","52","-sow","-of",tmp/"speech"])
            (tmp/"speech.vtt").write_bytes(tidy_asr_vtt((tmp/"speech.vtt").read_bytes()))
            parse_cues((tmp/"speech.vtt").read_bytes())
            os.replace(tmp/"speech.vtt",track)
    receipt = folder/(recipe+".json")
    track_sha = digest_file(track)
    if receipt.exists():
        original = read(receipt)
        if (original.get("source_sha256"),original.get("model_sha256"),original.get("transcript_sha256")) != (source_sha,model_sha,track_sha):
            raise ValueError("Stored ASR evidence has changed. Restore the verified transcript or move it and its receipt aside to rerun.")
    else:
        atomic(receipt,dict(source_sha256=source_sha,model_sha256=model_sha,transcript_sha256=track_sha,
                            clock=clock,source=str(media)))
    if offset == 0:
        return track
    # Camera = transcript + offset. Keep the unmodified ASR track on its original file clock.
    cues = parse_cues(track.read_bytes())
    mapped = [{**c,"start":round(c["start"]-offset,6),"end":round(c["end"]-offset,6)} for c in cues]
    if mapped[0]["start"] < 0:
        raise ValueError("Camera alignment maps spoken cues before transcript zero. Correct the source clock anchors to prepare this transcript.")
    clock_id = hashlib.sha256(repr(offset).encode()).hexdigest()[:16]
    converted = folder/(recipe+"."+clock_id+".cues.json")
    atomic(converted,dict(cues=mapped,raw_vtt=track.name,raw_sha256=track_sha,media_time_offset=offset))
    return converted


def prepare_episode(ws, ep, cfg, bindings, model_cache, delta):
    eid = ep["id"]
    need_words = not ep["cues"] and cfg.get("transcribe",True)
    raw = ep.get("media") or ""
    local = (ws/raw).resolve() if raw and not web_url(raw) else None
    want_camera = not local and cfg.get("pull_video_enclosures",False)
    if not need_words and not want_camera:
        return
    episode_binding = bindings.get(eid) or {}
    if episode_binding.get("episode_id") != eid:
        episode_binding = {}
    binding = episode_binding if episode_binding.get("full_episode") is True else {}
    source = binding or ep
    if binding:
        local = (ws/binding["media"]).resolve()
    offset = float(source.get("media_time_offset",0))
    if not math.isfinite(offset):
        raise ValueError("Source clock offset must be finite")
    folder = ws/"sources"/eid
    with lock(folder/".prepare.lock"):
        if local:
            if not local.is_file():
                raise ValueError("Configured whole-episode source file is missing")
            media = local
        else:
            url = ep.get("enclosure") or ""
            use_audio = need_words and cfg.get("use_enclosures",False)
            if not use_audio and not (want_camera and web_url(url) and enclosure_kind(ep)=="video"):
                if need_words:
                    partial = episode_binding or any(b.get("episode_id")==eid for b in bindings.values())
                    if partial:
                        raise ValueError("A camera excerpt is bound for rendering. For full-episode ASR bind a whole recording with --full-episode, or attach the episode transcript.")
                    raise ValueError("Supply a whole-episode recording or timed transcript, or enable its publisher enclosure")
                raise ValueError("No identified publisher video enclosure. Supply an episode camera for rendering.")
            media = enclosure(url,folder)
            offset = 0
        sha = digest_file(media)
        if local and source.get("media_sha256") and source["media_sha256"] != sha:
            raise ValueError("Source file hash differs from its declared camera binding")
        streams = probe(media,cfg)["streams"]
        has_audio = any(s.get("codec_type")=="audio" for s in streams)
        camera = any(s.get("codec_type")=="video" and not s.get("disposition",{}).get("attached_pic") for s in streams)
        if not has_audio:
            raise ValueError("Source contains no audio stream")
        if camera and (local or want_camera):
            delta.update(media=str(media), media_sha256=sha, media_time_offset=offset)
        if need_words:
            clock = "publisher enclosure" if not local else "local camera" if camera else "local audio"
            track = transcribe(folder,media,cfg,sha,clock,offset,model_cache)
            delta["transcript"] = str(track)
            if local and not camera:
                delta["media"] = ""
        if want_camera and not camera:
            raise ValueError("Probed enclosure contains audio without a camera stream. Supply a camera for rendering.")


def prepare(ws, snapshot_id, cfg):
    snapshot = load_snapshot(ws,snapshot_id)
    directory = ws/"sources"/snapshot_id
    manifest = directory/"overrides.json"
    bindings = read(ws/"camera-bindings.json") if (ws/"camera-bindings.json").exists() else {}
    model_cache = {}
    issues = []
    with lock(directory/".batch.lock"):
        rows = {r["id"]:r for r in read(manifest)["episodes"]} if manifest.exists() else {}
        for i,ep in enumerate(snapshot["episodes"],1):
            eid = safe_id(ep["id"])
            delta = {"id":eid}
            try:
                prepare_episode(ws,ep,cfg,bindings,model_cache,delta)
            except (OSError, ValueError, KeyError) as exc:
                issues.append(dict(id=eid,reason=str(exc)))
            if len(delta)>1:
                rows[eid] = delta
            else:
                rows.pop(eid,None)
            atomic(manifest,dict(episodes=list(rows.values())))
            atomic(directory/"status.json",dict(prepared=len(rows),processed=i,total=len(snapshot["episodes"]),issues=issues))
    return manifest,len(rows),issues


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", type=Path, required=True)
    cli.add_argument("--snapshot", required=True)
    args = cli.parse_args()
    ws = args.workspace.resolve()
    path, count, issues = prepare(ws, args.snapshot, settings(ws))
    print(json.dumps(dict(overrides=str(path), prepared=count, issues=issues),indent=2))

