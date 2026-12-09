# Podcast Editorial Kit

Give this folder to an editor who wants finished clips from a podcast. Open it as a project in Codex and say **“Go. Use this podcast”** with its publisher feed or an episode catalog. The project-local `podcast-editorial-desk` skill runs the desk. Use a fresh copy for each show.

## What you need

Python 3.11 or later runs the desk and the local review page using its standard library. Rendering also needs FFmpeg and ffprobe on PATH, or their paths in the show’s `desk.local.json`. FFmpeg needs the H.264 encoder libx264, AAC and the libass subtitles filter. Supply original camera and audio plus timestamped cues. Local whisper.cpp and a compatible model can create missing cues. Record what media the team can edit and distribute.

## Try the desk offline

Run these commands in a fresh copy of the extracted kit. The example has three invented timed lines and no camera file. It exercises setup and inventory without a network call.

```powershell
$desk = '.agents/skills/podcast-editorial-desk/scripts/desk.py'
python $desk --workspace 'Sample show' init --show sample --title 'Sample show' --catalog 'examples/sample-catalog.json'
python $desk --workspace 'Sample show' go --inventory-only
```

The inventory reports one episode with timed cues. For a real show, open the project and tell Codex which feed or catalog to use. To set it up directly, run `python $desk --workspace . init --show my-show --title "My Show" --catalog "catalog.json"` with a local `catalog.json` in the layout illustrated in the operator guide. Use `--feed` for a publisher RSS feed. A project with a saved show can start with **“Go.”**

## Install into an existing project

From this kit’s root, run the following with the destination project folder. This copies the skill, viewer and scripts to its project-local `.agents/skills` folder. If the named skill already exists, the installer preserves it and reports that path.

```powershell
python .agents/skills/podcast-editorial-desk/scripts/install.py "../My Podcast"
```

Open the destination folder in Codex and say **“Use $podcast-editorial-desk. Go with [publisher feed or local catalog].”** The first setup saves the show configuration. In a project with existing agent instructions, add the sentence **“When I say Go for this podcast, use $podcast-editorial-desk and desk.json.”**

## Review and improve

- Ask for a batch size, for example **“Review the newest 100 episodes. Give me three picks per episode where the material earns it.”** The desk pins the inventory, eligible transcript cues and selection settings. Set both `per_episode` and `max_clips` to match the desired output before freezing.
- Use **“Run the same snapshot with [other model]”** for a model comparison. Start each independent selector with the same materials. An actual model switch requires the other runtime.
- Use **“Open review”** to play one clip at a time. Choose Keep, Rework or Pass. A headline-only note leaves the clip verdict open. Time-specific changes, editor identities and versions stay attached to the cut.
- Use **“Learn my taste from my reviews”** to draft evidence-backed rules. Keep held-out episodes out of optimization. Compare the draft against a strong generic baseline using the same model; a tie, loss or inconclusive result is a valid outcome.
- If a clip goes live, keep its actual final wording and any dated performance observations alongside the show. The agent can pair the editor’s changes with the draft and test a new rule. The editor decides which rule to adopt.

The [operator guide](.agents/skills/podcast-editorial-desk/references/operator.md) covers feed, catalog, render and recovery commands. The [taste method](.agents/skills/podcast-editorial-desk/references/taste-method.md) covers blinded trials, promotion, rollback and profile transfer.

To share the workflow again, pass on the original clean kit. A working show folder accumulates private masters, comments, model packets and exports.
