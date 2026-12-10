"""Record a short interval of a playing YouTube watch tab with its original audio."""
import argparse
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import math
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qs, urlsplit
import uuid

from media_tools import atomic, digest_file, lock

RECORDER = Path(__file__).resolve().parents[1] / "assets" / "recorder"


def video_id(url):
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"} and parts.path == "/watch":
        value = parse_qs(parts.query).get("v", [""])[0]
    elif parts.scheme == "https" and parts.hostname == "youtu.be":
        value = parts.path.removeprefix("/")
    else:
        value = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        raise argparse.ArgumentTypeError("Expected a YouTube watch-page or youtu.be link")
    return value


class RecorderPage(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def choose_quality(source):
    """Use the same standard-resolution choices available in the watch player."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    settings = source.locator("button.ytp-settings-button")
    if not settings.is_visible():
        return
    settings.click()
    try:
        quality = source.get_by_role("menuitem", name=re.compile("Quality", re.I)).last
        quality.click(timeout=3000)
        choices = source.get_by_role("menuitemradio")
        choices.first.wait_for(timeout=3000)
        for height in (1080, 720):
            match = choices.filter(has_text=re.compile(rf"^\s*{height}p(?!.*Premium)", re.I)).first
            if match.count():
                match.click(timeout=3000)
                source.wait_for_function("h => document.querySelector('video')?.videoHeight >= h", arg=height, timeout=10000)
                break
    except PlaywrightTimeout:
        # Available player controls vary. The trace records actual quality throughout.
        pass
    finally:
        source.keyboard.press("Escape")


def record(args, server, playwright):
    title = "Clip Loop capture " + uuid.uuid4().hex
    # Let normal playback buffer before the in point. An immediate backwards seek
    # after switching quality can leave some long-form episodes waiting for data.
    url = f"https://www.youtube.com/watch?v={args.video}&t={max(0,int(args.start)-6)}s"
    browser = playwright.chromium.launch(channel="chrome", headless=True, ignore_default_args=["--mute-audio"],
        args=["--screen-info={1920x1080}", "--window-size=1920,1080", "--autoplay-policy=no-user-gesture-required",
              "--auto-select-tab-capture-source-by-title=" + title])
    try:
        context = browser.new_context(no_viewport=True)
        source = context.new_page()
        source.goto(url, wait_until="domcontentloaded", timeout=45000)
        video = source.locator("video").first
        video.wait_for(state="attached")
        source.wait_for_function("""end => {
          const v=document.querySelector('video');
          return v && v.readyState>=2 && v.duration>=end && !document.querySelector('.ad-showing');
        }""", arg=args.end, timeout=60000)
        original_title = source.title()
        choose_quality(source)
        cc = source.locator("button.ytp-subtitles-button")
        if cc.count() and cc.get_attribute("aria-pressed") == "true":
            cc.click()
        # A quality switch may replace the media element and resume it after its first seek.
        # Read the element again while the player settles, and pause the replacement if needed.
        for trial in range(45):
            state = video.evaluate("v=>({time:v.currentTime,ready:v.readyState,paused:v.paused,seeking:v.seeking,height:v.videoHeight})")
            if trial%8==0:
                print("Seeking",state,flush=True)
            if state["ready"]>=2 and not state["seeking"] and abs(state["time"]-args.start)<.5 and state["paused"]:
                break
            video.evaluate("""(v,t)=>{
                v.volume=1;v.muted=false;
                if (v.seeking) return;
                if (v.currentTime < t-.35 && v.currentTime >= t-15) {
                    if (v.paused) void v.play().catch(()=>{});
                } else {
                    v.pause();
                    if (Math.abs(v.currentTime-t)>=.5) v.currentTime=t;
                }
            }""",args.start)
            time.sleep(.25 if not state["seeking"] else .6)
        else:
            raise ValueError(f"Watch page could not position the passage: {state}")
        fs = source.locator("button.ytp-fullscreen-button")
        fs.click()
        source.mouse.move(0,0)
        frame = video.bounding_box()
        source.evaluate("s=>document.title=s",title)
        rec = context.new_page()
        rec.goto(f"http://127.0.0.1:{server.server_port}/recorder.html")
        rec.locator("#tab").click()
        rec.wait_for_function("!document.querySelector('#start').disabled",timeout=15000)
        rec.locator("#start").click()
        rec.get_by_text("Recording picture and audio.").wait_for(timeout=10000)
        source.bring_to_front()
        clock = time.monotonic()
        video.evaluate("v=>v.play()")
        print(f"Recording {original_title} from {args.start:g} to {args.end:g}",flush=True)
        trace = []
        last_good = clock
        furthest = args.start
        diagnostic = args.receipt.with_suffix(".partial.json")
        while time.monotonic()-clock < args.end-args.start+25:
            row = video.evaluate("""v=>{
                const r=v.getBoundingClientRect();
                return {time:v.currentTime, playing:!v.paused, ready:v.readyState,
                    width:v.videoWidth, height:v.videoHeight, ad:!!document.querySelector('.ad-showing'),
                    viewport:[innerWidth,innerHeight], box:[r.x,r.y,r.width,r.height], fullscreen:!!document.fullscreenElement};
            }""")
            row["elapsed"] = round(time.monotonic()-clock,3)
            trace.append(row)
            if len(trace)%14==1:
                print(row,flush=True)
                atomic(diagnostic,{"source":url,"requested":[args.start,args.end],"trace":trace})
            if row["ad"]:
                raise ValueError("An ad interrupted the selected interval")
            if row["time"]>=args.end:
                break
            if row["time"] > furthest + .1:
                furthest = row["time"]
                last_good = time.monotonic()
            elif time.monotonic() - last_good > 10:
                atomic(diagnostic, {"source": url, "requested": [args.start, args.end], "trace": trace})
                raise ValueError(f"Playback stopped at {furthest:.2f}s. See {diagnostic} and capture shorter overlapping windows.")
            if not row["playing"] and row["ready"]>=2:
                video.evaluate("v=>v.play()")
            time.sleep(.35)
        if trace[-1]["time"]<args.end:
            raise ValueError(f"Watch-page playback stopped at {trace[-1]}; see {diagnostic}")
        rec.locator("#stop").click()
        with rec.expect_download(timeout=15000) as result:
            rec.locator("#save").click()
        staging = args.output.with_name(args.output.name+".part")
        result.value.save_as(staging)
        if staging.stat().st_size<1000:
            raise ValueError("Empty tab recording")
        receipt = dict(source=url, method="Chrome selected-tab screen recording with tab audio",
                       title=original_title, utc=datetime.now(timezone.utc).isoformat(),
                       requested=[args.start,args.end],video_box=frame,trace=trace,browser=browser.version,
                       sha256=digest_file(staging))
        staging.rename(args.output)
        atomic(args.receipt,receipt)
        diagnostic.unlink(missing_ok=True)
        print(f"Recorded {original_title}: {args.output}",flush=True)
    finally:
        browser.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=video_id,metavar="WATCH_URL")
    p.add_argument("start",type=float,help="Start on the watch-page clock (seconds)")
    p.add_argument("end",type=float,help="End on the watch-page clock (seconds)")
    p.add_argument("output",type=Path,help="New local .webm file")
    p.add_argument("--receipt",type=Path,help="Local player-clock JSON (default <output-stem>.json)")
    a=p.parse_args()
    if not all(map(math.isfinite,(a.start,a.end))) or a.start<0 or not 0<a.end-a.start<=150:
        p.error("Choose a window of up to 150 seconds with a nonnegative start")
    a.receipt=a.receipt or a.output.with_suffix(".json")
    if a.output.suffix.lower()!=".webm" or a.receipt.suffix.lower()!=".json" or a.output.exists() or a.receipt.exists():
        p.error("Use new .webm and .json paths for this take")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        p.exit(1,"Tab automation needs Python Playwright and desktop Chrome. The recorder also opens manually.\n")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with lock(a.output.with_suffix(".capture.lock")):
        if a.output.exists() or a.receipt.exists():
            p.error("This take already exists. Choose a new name.")
        with ThreadingHTTPServer(("127.0.0.1",0),partial(RecorderPage,directory=RECORDER)) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                with sync_playwright() as playwright:
                    record(a,server,playwright)
            finally:
                server.shutdown()


if __name__=="__main__":
    main()
