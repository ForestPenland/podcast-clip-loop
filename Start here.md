# Start using Podcast Clip Loop

Give the agent a publisher feed or a local episode catalog and a working folder for the show. The `podcast-editorial-desk` skill contains the editorial instructions, Python tools and review page. Each show keeps its own media and feedback.

## Find and cut your first clip

[Open the interactive example](https://forestpenland.github.io/podcast-clip-loop/) to choose a moment and see the agent’s pick. To make a cut with your own AI, [get the starter ZIP and copy the prompt](https://forestpenland.github.io/podcast-clip-loop/#try). Extract the whole ZIP, open **Podcast-Clip-Loop** in Codex, Claude Code or another agent with file and shell access, and paste the prompt. The skill, recording and timed transcript are included.

Use Python 3.11 or later. For video, put FFmpeg and ffprobe on your PATH. Run \`python first_run.py\` in the extracted folder to check your setup. Your agent can still find a passage if the video tools are missing.

## Try the desk offline

You need Python 3.11 or later and a browser. Get a copy of the public repo once.

```sh
git clone https://github.com/ForestPenland/podcast-clip-loop.git
cd podcast-clip-loop
```

From that folder, start the demo.

```sh
python demo.py
```

1. Enter a reviewer name and play *The case of the empty shelf*. The silent, seven-second sample pairs three captioned lines of fictional dialogue with an original illustration.
2. Pause on the interviewer’s question. Type a **Timecoded note** and click **Add**. Choose **Keep**, **Rework** or **Pass**, then **Save here**.
3. Open **Review headline**, choose **Needs a rewrite**, type the headline you would publish, and click **Save headline**. Open **Queue → Export my feedback** to see both decisions together.

Press **Ctrl+C** in the terminal when you’re done. The demo stores your reviews in `.clip-loop-demo/` inside this checkout. Run it again and use the same reviewer name to revisit them. To open the printed local URL yourself, run `python demo.py --no-browser`. If the default port is busy, run `python demo.py --port 0`.

## Use your own material

Python’s standard library runs the desk and the local review page. Rendering also needs FFmpeg and ffprobe on PATH, or their paths in the show’s `desk.local.json`. FFmpeg needs the H.264 encoder libx264, AAC and the libass subtitles filter. Supply original camera and audio plus timestamped cues. Local whisper.cpp and a compatible model can create missing cues. Record what media the team can edit and distribute.

To inspect the catalog format, load the demo’s three invented cues into a sample workspace.

```sh
python skills/podcast-editorial-desk/scripts/desk.py --workspace "Sample show" init --show sample --title "Sample show" --catalog examples/sample-catalog.json
python skills/podcast-editorial-desk/scripts/desk.py --workspace "Sample show" go --inventory-only
```

The inventory reports `inventory: 1` and `timed_episodes: 1`. For a real show, change the workspace, show name and catalog. Use `--feed` in place of `--catalog` for a publisher RSS feed. Ask your agent to run the selection with its actual model. The [operator guide](skills/podcast-editorial-desk/references/operator.md) covers inputs, selection and source binding.

## Install into an existing project

For a plugin-enabled host, follow the [plugin installation guide](docs/agent-plugins.md). For a standalone skill, copy the entire `skills/podcast-editorial-desk` directory to your agent’s skill directory, or run the installer below. It installs into `.agents/skills` inside the destination project by default. Supply `--skills-dir` for another skill directory.

```sh
python skills/podcast-editorial-desk/scripts/install.py "../My Podcast"
```

Open the destination project with your agent and ask it to **use the podcast-editorial-desk skill with your feed or catalog**. In the project’s instructions, you can add **“When I say Go for this podcast, use the podcast-editorial-desk skill and the show’s desk.json.”** An agent without skill discovery can read `SKILL.md` by path and run the scripts beside it.

## Review and improve

- Ask for a batch size, for example **“Review the newest 100 episodes. Give me three picks per episode where the material earns it.”** The desk pins the inventory, eligible transcript cues and selection settings. Set both `per_episode` and `max_clips` to match the desired output before freezing.
- Use **“Run the same snapshot with [other model]”** for a model comparison. Start each independent selector with the same materials. An actual model switch requires the other runtime.
- Use **“Open review”** to play one clip at a time. Choose Keep, Rework or Pass. A headline-only note leaves the clip verdict open. Time-specific changes, editor identities and versions stay attached to the cut.
- Use **“Learn my taste from my reviews”** to draft evidence-backed rules. Keep held-out episodes out of optimization. Compare the draft against a strong generic baseline using the same model; a tie, loss or inconclusive result is a valid outcome.
- If a clip goes live, keep its actual final wording and any dated performance observations alongside the show. The agent can pair the editor’s changes with the draft and test a new rule. The editor decides which rule to adopt.

The [taste method](skills/podcast-editorial-desk/references/taste-method.md) covers blinded trials, promotion, rollback and profile transfer.

Share the clean plugin or source repository with other teams. A working show folder accumulates private masters, comments, model packets and exports.
