# Run a show

Use Python 3.11 or later. Scouting from supplied timed tracks requires only the Python standard library. Rendering uses FFmpeg and ffprobe with libx264, AAC and libass. For local transcription, supply whisper.cpp's whisper-cli and a compatible GGML model for the show's language.

## Install and say Go

If your agent has already loaded the plugin, use its installed skill directly. For a standalone project installation, run these commands from the directory containing this skill’s `SKILL.md`. The installer prints the path to the installed skill.

~~~powershell
python scripts/install.py "C:\Shows\Example"
python scripts/desk.py --workspace "C:\Shows\Example" init --show example --title "Example Podcast" --catalog "C:\Incoming\episodes.json"
~~~

The default install directory is `.agents/skills` in the chosen project. To use another agent’s skill directory, pass `--skills-dir DIRECTORY` to the installer. A relative directory is resolved against the project. A host that reads Markdown and runs shell commands can also open `SKILL.md` directly, with its sibling scripts, references and assets present.

Open the show project and ask the agent to use `podcast-editorial-desk`. On a configured show, **Go** resumes the saved desk. If the host uses a project instruction file, add the instruction to use this skill when the editor says Go. For a publisher feed, substitute `--feed RSS_URL` for `--catalog FILE`. Use a feed URL that returns RSS XML. The agent can resolve a public show page to the publisher's feed. A feed can advertise timed text in VTT, SRT or JSON. Where the publisher permits use, set `--use-enclosures` at setup for local speech transcription. For an authorized video podcast with RSS video files, `--pull-video-enclosures` opts into downloading its media for the edit.

A show can supply this catalog with local paths relative to the catalog. Times are seconds in the exact named media edition. Include media_sha256 to pin the expected bytes. A transcript can also be an array of inline `cues` with numeric start, end and text. The desk rejects malformed cue order and preserves the original words.

~~~json
{
  "episodes": [
    {
      "id": "show-102", "title": "The last order", "date": "2026-11-24",
      "url": "https://example.org/show/102",
      "media": "masters/102.mp4", "transcript": "captions/102.vtt"
    }
  ]
}
~~~

Use `desk.local.json` in the show workspace for local tool paths. These settings override desk.json. Relative file paths resolve from the show workspace. Bare executable names are looked up on PATH. Paths below illustrate the Windows format.

~~~json
{
  "ffmpeg": "C:/Tools/ffmpeg/bin/ffmpeg.exe",
  "ffprobe": "C:/Tools/ffmpeg/bin/ffprobe.exe",
  "whisper_cli": "C:/Tools/whisper/whisper-cli.exe",
  "ggml": "C:/Models/ggml-base.en.bin",
  "language": "en"
}
~~~

## Batch size and source clocks

`limit` sets the episode count (default 100). `per_episode` caps nonoverlapping picks per episode (default 2), and `max_clips` caps final review volume (default 12). To retain every qualifying selection from 100 episodes at up to two per episode, set max_clips to 200 before freezing. The selector may abstain. Scores order nominations within a model run. A score is an editorial proposal and carries no audience forecast.

Go reads and checkpoints the inventory before inference. Whisper transcribes missing tracks locally and caches them by source bytes and model. Audio-only podcast enclosures support scouting. For each selected moment, the renderer needs a video master with the original sound and the same clock, or a verified source mapping. RSS inserted ads and YouTube edits can shift that clock. Bind a full episode camera for subsequent source preparation with `--full-episode` only when it really spans the whole episode.

To make a local camera take from an official public watch link, use the [automated tab recorder](snipd.md#capture-the-selected-passage). If the team has an existing screen recording, match a spoken anchor near the opening and confirm the ending against the source cue. For example, if transcript second 380.5 is camera second 9.2, bind those actual points. Supplying a candidate ID limits the binding to one excerpt. The recorder in assets/recorder captures a normal user-selected browser tab with tab audio and saves locally. It requires the browser's screen-sharing picker. Open recorder.html directly in Chrome or serve that folder on localhost if the browser requires it.

~~~powershell
python scripts/desk.py --workspace SHOW bind --episode EP --candidate CANDIDATE --file "C:\Intake\camera.webm" --transcript-at 380.5 --camera-at 9.2 --note "Matched the first question and final answer to this camera take"
python scripts/desk.py --workspace SHOW finish --run RUN
~~~

The default render fits the entire source frame in portrait. It uses a title above landscape picture, source-timed captions, original audio, loudness normalization and a full decode check. `crops` in desk.local.json maps episode IDs to a source-pixel rectangle [width,height,x,y] if a verified static crop better suits a particular show. Cuts with overlapping speakers or multi-camera changes deserve a human reframe before release. To retain both edits, use desk.py finish --run RUN --revision tighter-framing. This reuses the model decisions and preserves the earlier render and its annotations.

### Keeping a finished camera edit in the desk

For a cut with hand-timed captions or a multi-take camera edit, save the completed MP4 and the original recordings inside the show workspace. Put the following receipt in `runs/RUN/conforms/CANDIDATE.json` before `finish`. For a new named edit, use `conforms/REVISION/CANDIDATE.json` and `finish --revision REVISION`. Preserve the previous files when revising a reviewed export.

```json
{
  "candidate": "CANDIDATE",
  "start": 380.5,
  "end": 405.1,
  "camera_duration": 24.6,
  "opening_words": "First spoken words",
  "closing_words": "Last spoken words",
  "sources": [{"file": "sources/camera/take.webm", "sha256": "ACTUAL_SHA256"}],
  "export": {"file": "videos/clip.mp4", "sha256": "ACTUAL_SHA256"}
}
```

Use the actual fine-trimmed **transcript clock** inside the frozen selection. If the camera edition pauses or cuts differently, set `camera_duration` to the duration from the conformed camera timeline. List each recorded source in edit order and keep the watch-page clocks in the edit log. Both Go and finish check every file fingerprint, check both streams and their duration, fully decode the vertical export and register it in the usual review queue. This preserves the finished framing and captions on replay. Select a new revision when changing a cut.

## Model adapters and recovery

| Provider | How it runs |
| --- | --- |
| native | The current agent processes the saved packets. Run it under each actual desired model. State records the identity supplied by the host. |
| ollama | Calls the loopback Ollama chat endpoint with an already installed local model. `go --provider ollama --model INSTALLED_MODEL`. |
| codex | Uses the signed-in Codex CLI with its explicitly selected model, read-only sandbox and ephemeral execution. The underlying account must expose that model to the CLI. |
| command | Configure `provider_argv` as a JSON array naming the executable and arguments. Go runs it from the show workspace. One UTF-8 packet arrives on stdin. Return one schema-valid JSON response on stdout. EDITORIAL_DESK_MODEL supplies the requested model name. |

The native and local paths need no API keys. A selected external CLI adapter receives the packet text, including any pinned taste examples. The adapter does not receive video files. Use a fresh label when changing runtime configuration for the same model.

~~~powershell
python scripts/desk.py --workspace SHOW go --inventory-only
python scripts/desk.py --workspace SHOW go --model MODEL_A
python scripts/desk.py --workspace SHOW go --snapshot SNAPSHOT --model MODEL_B --provider native
python scripts/pipeline.py --workspace SHOW status --run RUN
python scripts/pipeline.py --workspace SHOW compare --runs RUN_A RUN_B
python scripts/desk.py --workspace SHOW learn --profile personal --reviewer "Editor"
~~~

Snapshots are immutable. A pinned replay always keeps its material and taste. To repair a source, attach the missing track or media and freeze a new snapshot from the previous one with overrides. Reuse the repaired snapshot for both comparison arms. If a command adapter fails, read the packet error, fix the provider and repeat the same run. The desk skips accepted packets. A corrupt selections file can be rebuilt from accepted responses using `pipeline.py rebuild --run RUN` with the workspace option before the subcommand.

The local browser serves files from the show's review.json. The editor's revisions live in feedback.sqlite3. Use review.py --export for an interoperable JSON copy, and taste.py export/import for a chosen version of their editorial profile. A full profile carries its cited examples. Keep separate profiles for personal and team use. To hand over only the reusable machinery, transfer the clean skill ZIP. To back up an entire desk, close the server and copy the show workspace and any referenced external masters.

