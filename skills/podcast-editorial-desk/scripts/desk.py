"""Run a podcast editorial desk from a saved show workspace."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from media_tools import atomic, digest_file, lock, read, settings
import pipeline
from pipeline_sources import safe_id, web_url
from render import render
from sources import prepare

SCRIPTS = Path(__file__).resolve().parent


def child(ws, script, *args, text=False):
    cmd = [sys.executable, str(SCRIPTS/script),"--workspace",str(ws),*map(str,args)]
    result = subprocess.run(cmd,encoding="utf-8",errors="replace",capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip() if text else json.loads(result.stdout)


def init(ws, a):
    cfg = ws/"desk.json"
    if cfg.exists() or (ws/"review.json").exists():
        raise ValueError("This workspace already has a desk. Choose a separate folder for another show")
    cfgdata = dict(show=a.show,title=a.title or a.show,profile=a.profile,provider=a.provider,limit=a.limit,
                   per_episode=a.per_episode,max_clips=a.max_clips,transcribe=True,use_enclosures=a.use_enclosures,
                   pull_video_enclosures=a.pull_video_enclosures)
    if a.model:
        cfgdata["model"] = a.model
    if a.feed:
        if not web_url(a.feed):
            raise ValueError("--feed takes an HTTP(S) publisher RSS URL")
        cfgdata["feed"]=a.feed
    else:
        catalog=Path(a.catalog).resolve()
        if not catalog.is_file():
            raise ValueError("Local episode catalog was not found")
        cfgdata["catalog"]=os.path.relpath(catalog,ws)
    atomic(cfg,cfgdata)
    atomic(ws/"review.json",dict(show=a.show,title=a.title or a.show,clips=[]))
    if not (ws/"AGENTS.md").exists():
        (ws/"AGENTS.md").write_text("# Podcast editorial desk\n\nWhen the editor says Go in this show workspace, use the podcast-editorial-desk skill and desk.json. Resume the saved run with the active model, drive outstanding packets, render, and open local review. Keep distribution a separate editor decision.\n",encoding="utf-8")
    return {"configured":str(cfg),"next":"Go"}


def active_taste(ws,cfg):
    profile=cfg.get("profile")
    if profile and child(ws,"taste.py","history","--profile",profile)["active"]:
        return Path(child(ws,"taste.py","active","--profile",profile,text=True))
    return ws/cfg["starter_taste"] if cfg.get("starter_taste") else None


def go(ws,a):
    cfg=settings(ws)
    if "show" not in cfg:
        raise ValueError("Configure the show once using init --show ... --feed URL or --catalog FILE")
    if a.profile:
        cfg["profile"]=a.profile
    model=a.model or cfg.get("model")
    if not a.inventory_only and not model:
        raise ValueError("Pass --model with the current agent model ID, or configure it in desk.json")
    def engine(*argv):
        return pipeline.run_cli(["--workspace",str(ws),*map(str,argv)])
    statefile=ws/"session.json"
    source_report = None
    with lock(ws/".session.lock"):
        state=read(statefile) if statefile.exists() else {}
        sid=a.snapshot or (None if a.refresh else state.get("snapshot_id"))
        pinned = a.snapshot is not None
        taste=None if pinned else active_taste(ws,cfg)
        if not sid:
            options=[]
            for field in ("limit","per_episode","max_clips","max_seconds","chunk_cues"):
                if field in cfg:
                    options.extend(["--"+field.replace("_","-"),cfg[field]])
            if cfg.get("overrides"):
                options.extend(["--overrides", ws/cfg["overrides"]])
            source=["--feed",cfg["feed"]] if cfg.get("feed") else ["--catalog",ws/cfg["catalog"]]
            sid=engine("freeze",*source,*options,*((["--taste",taste]) if taste else []))["snapshot_id"]
            state["snapshot_id"]=sid
            atomic(statefile,state)
        snap=pipeline.load_snapshot(ws,sid)
        # A pinned replay uses exactly its original tracks and taste. A normal Go adopts a promoted profile.
        taste_text=taste.read_text(encoding="utf-8-sig") if taste else ""
        if not pinned and taste_text!=snap["taste"]["text"]:
            if not taste:
                taste=ws/"taste"/"generic.md"
                taste.parent.mkdir(parents=True,exist_ok=True)
                taste.write_text("",encoding="utf-8")
            sid=engine("freeze","--from-snapshot",sid,"--taste",taste)["snapshot_id"]
            snap=pipeline.load_snapshot(ws,sid)
        if not a.inventory_only and not pinned and (cfg.get("transcribe",True) and any(not e["cues"] for e in snap["episodes"])
                                                   or cfg.get("pull_video_enclosures") and any(not e["media"] for e in snap["episodes"])):
            overrides,count,issues=prepare(ws,sid,cfg)
            source_report = {"prepared":count,"issues":issues,"details":str(overrides.parent/"status.json")}
            if count:
                sid=engine("freeze","--from-snapshot",sid,"--overrides",overrides)["snapshot_id"]
        splits=child(ws,"taste.py","split","--catalog",ws/"snapshots"/(sid+".json"),"--holdout",cfg.get("holdout",.2))
        atomic(ws/"splits.json",splits)
        state["snapshot_id"]=sid
        atomic(statefile,state)
    if a.inventory_only:
        frozen=pipeline.load_snapshot(ws,sid)
        return dict(snapshot_id=sid, inventory=len(frozen["episodes"]), timed_episodes=sum(bool(e["cues"]) for e in frozen["episodes"]))
    provider=a.provider or cfg.get("provider","native")
    opts=[]
    if provider!="native":
        command=cfg.get("provider_argv") if provider=="command" else [sys.executable,str(SCRIPTS/"model_adapter.py"),provider]
        if not command:
            raise ValueError("Configure provider_argv as an argument array in desk.local.json")
        opts=["--provider-json",json.dumps(command),"--timeout",cfg.get("timeout_seconds",360)]
        if provider=="command":
            opts+=["--provider-cwd",ws]
    if a.batch_size:
        opts+=["--batch-size",a.batch_size]
    report=engine("run","--snapshot",sid,"--model",model,"--label",a.label,*opts)
    if source_report:
        report["source_report"]=source_report
    if not report["pending_packets"]:
        report["render"]=render(ws,report["run_id"])
    return report


def bind(ws,a):
    if not a.file.is_file():
        raise ValueError("Camera file is missing")
    safe_id(a.episode)
    file=a.file.resolve()
    import math
    if not all(math.isfinite(t) and t>=0 for t in (a.transcript_at,a.camera_at)):
        raise ValueError("Clock anchors must be finite and nonnegative")
    key=safe_id(a.candidate) if a.candidate else a.episode
    new=dict(media=os.path.relpath(file,ws),media_sha256=digest_file(file),media_time_offset=a.camera_at-a.transcript_at,
             episode_id=a.episode,source_note=a.note,full_episode=a.full_episode and not a.candidate)
    with lock(ws/".bindings.lock"):
        path=ws/"camera-bindings.json"
        data=read(path) if path.exists() else {}
        data[key]=new
        atomic(path,data)
    return {"bound":key,"offset":new["media_time_offset"],"sha256":new["media_sha256"]}


def learn(ws,a):
    profile=a.profile or settings(ws).get("profile","team")
    path=ws/"taste"/"feedback-export.json"
    child(ws,"review.py","--export",path,text=True)
    options=["--profile",profile,"--feedback",path]
    if a.reviewer:
        options+=["--reviewer",a.reviewer]
    corpus=child(ws,"taste.py","corpus",*options)
    if not corpus["evidence"]:
        return dict(status="awaiting_training_reviews",profile=profile,excluded=corpus["excluded_counts"])
    target=ws/"taste"/("training-"+safe_id(profile)+".json")
    atomic(target,corpus)
    if a.rules:
        draft=child(ws,"taste.py","draft",*options,"--rules",a.rules)
        return {"profile":profile,"draft":draft,"training_evidence":str(target)}
    return {"profile":profile,"training_evidence":str(target),"evidence_count":len(corpus["evidence"]),
            "next":"Use the taste method to write cited rules, then repeat learn with --rules FILE"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace",type=Path,default=Path.cwd())
    cmd=p.add_subparsers(dest="cmd",required=True)
    i=cmd.add_parser("init")
    i.add_argument("--show",required=True,type=safe_id)
    i.add_argument("--title")
    source=i.add_mutually_exclusive_group(required=True)
    source.add_argument("--feed");source.add_argument("--catalog")
    i.add_argument("--limit",type=int,default=100);i.add_argument("--max-clips",type=int,default=12)
    i.add_argument("--per-episode",type=int,default=2);i.add_argument("--profile",default="team")
    i.add_argument("--model");i.add_argument("--provider",choices=("native","codex","ollama","command"),default="native")
    i.add_argument("--use-enclosures",action="store_true")
    i.add_argument("--pull-video-enclosures",action="store_true")
    g=cmd.add_parser("go")
    origin=g.add_mutually_exclusive_group()
    origin.add_argument("--snapshot");origin.add_argument("--refresh",action="store_true")
    g.add_argument("--inventory-only",action="store_true");g.add_argument("--model")
    g.add_argument("--provider",choices=("native","codex","ollama","command"))
    g.add_argument("--label",default="default");g.add_argument("--batch-size",type=int)
    g.add_argument("--profile",help="Choose a personal or team taste profile")
    r=cmd.add_parser("finish");r.add_argument("--run",required=True)
    r.add_argument("--revision",help="Preserve the old edit while rendering a new framing or source binding")
    b=cmd.add_parser("bind");b.add_argument("--episode",required=True);b.add_argument("--candidate")
    b.add_argument("--file",required=True,type=Path);b.add_argument("--transcript-at",required=True,type=float)
    b.add_argument("--camera-at",required=True,type=float);b.add_argument("--note",required=True)
    b.add_argument("--full-episode",action="store_true",help="Certify this master covers the whole episode for source preparation")
    l=cmd.add_parser("learn")
    l.add_argument("--profile")
    l.add_argument("--reviewer")
    l.add_argument("--rules",type=Path)
    viewer=cmd.add_parser("review")
    viewer.add_argument("--no-browser",action="store_true")
    viewer.add_argument("--port",type=int,default=0)
    a=p.parse_args()
    ws=a.workspace.resolve()
    if a.cmd=="review":
        sys.exit(subprocess.call([sys.executable,str(SCRIPTS/"review.py"),"--workspace",str(ws),
                                  "--port",str(a.port),*(["--no-browser"] if a.no_browser else [])]))
    if a.cmd=="finish":
        coverage=pipeline.run_cli(["--workspace",str(ws),"status","--run",a.run])
        if coverage["pending_packets"]:
            raise ValueError("Unanswered packets remain. Resume the selector before rendering the final ranking")
        result={"coverage":coverage,"render":render(ws,a.run,a.revision)}
    else:
        result={"init":init,"go":go,"bind":bind,"learn":learn}[a.cmd](ws,a)
    print(json.dumps(result,indent=2,ensure_ascii=True))


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError) as exc:
        sys.exit(f"Editorial Desk: {exc}")

